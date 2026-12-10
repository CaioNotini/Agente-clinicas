"""Processamento de mensagem recebida: lock da conversa por sessao app_clinicas (etapa 4.4).

O worker (app/jobs/worker.py) consome a fila como worker_jobs (LOGIN e BYPASSRLS),
conta que o codigo do worker usa so para a tabela jobs e que nao tem INSERT nem
UPDATE em conversas (grants completos em docs/decisions/0002-contas-de-banco.md).
A escrita especifica de clinica desta etapa, buscar-ou-criar e travar a conversa,
NAO pode usar essa conexao: ela roda numa sessao app_clinicas propria, sujeita ao
RLS, com app.tenant_id definido na propria transacao (via conversa_travada). O
filtro por tenant_id dentro do lock e a segunda barreira de isolamento (ADR 0002).

Esta funcao e ligada ao worker pelo ponto de extensao `processamento=` de
processar_um/rodar. O main() do worker a injeta com o cliente LLM (tarefa 7.2).
A conexao worker_jobs recebida nao e usada para a escrita de clinica.

Tarefa 7.2: com a conversa travada, le a mensagem do job e a classifica (regra e
LLM, app/classification/classificador.py). O resultado vai so ao log estruturado,
sem conteudo nem telefone. O estado da conversa nao muda. A transicao dirigida
pela classificacao entra nas tarefas seguintes (ADR 0003).

Tarefa 7.4: com urgencia ou clinico_bloqueado aceito na decisao, grava uma linha
em log_auditoria (app/auditoria/registro.py, ADR 0013) na sessao app_clinicas da
conversa, na mesma transacao da conclusao do job (ADR 0008). Um retry nao duplica a
linha, porque a tentativa que falha desfaz tudo.

Tarefa 9.5: a regra de urgência precede o parser determinístico. A confirmação
consome a pendência, grava o efeito e conclui o job sob o mesmo lock, sem LLM.
"""
import json
import re
import time
from contextlib import contextmanager
from datetime import datetime, timezone

import structlog
from sqlalchemy import text

from app.auditoria.registro import gravar_registro, montar_registro
from app.classification.classificador import (
    classificar_com_caminho,
    classificar_so_regra,
)
from app.classification.resultado import ADMINISTRATIVO, AGENDAMENTO, CLINICO_BLOQUEADO, URGENCIA, aplicar_limites, decidir
from app.conhecimento.resposta import responder_duvida
from app.core.conversas import conversa_travada, gravar_estado
from app.core.erros import ErroPermanente
from app.core.estados import COLETANDO_INFO, ENCERRADA, ESCALADA, IDLE
from app.core.pendencias_conversa import oferecer_handoff, texto_confirmacao, texto_opcoes_urgencia
from app.core.prazo_job import ClienteComPrazo, PrazoJobEsgotado
from app.core.turno_confirmacao import tratar_confirmacao
from app.db.database import SessionLocal
from app.jobs.queue import concluir_job
from app.mensagens.fixas import (
    MENSAGEM_ATENDIMENTO_INDISPONIVEL,
    MENSAGEM_BLOQUEIO_CLINICO_BASE,
    MENSAGEM_OFERTA_AVISO_URGENCIA,
    MENSAGEM_OFERTA_HANDOFF,
    MENSAGEM_SEM_INFORMACAO_BASE,
    MENSAGEM_URGENCIA,
    montar_sem_informacao,
)
from app.mensagens.saida import TIPO_URGENCIA, gravar_saida, id_saida
from app.tools.turno_disponibilidade import consultar_no_turno

log_estruturado = structlog.get_logger(__name__)
_PEDIDO_NOVO = re.compile(r"\b(?:agendar|marcar|agende|marque)\b", re.IGNORECASE)


class MensagemNaoEncontrada(ErroPermanente):
    """A mensagem do job nao existe para o tenant e o contato do job."""


def _contato_do_payload(payload):
    """Extrai contato_telefone do payload do job, aceitando dict ou JSON em texto."""
    if payload is None:
        raise ValueError("job sem payload: contato_telefone ausente")
    dados = payload if isinstance(payload, dict) else json.loads(payload)
    contato = dados.get("contato_telefone")
    if not contato:
        raise ValueError("payload sem contato_telefone")
    return contato


def _mensagem_do_payload(payload):
    """Extrai mensagem_id do payload do job, aceitando dict ou JSON em texto."""
    dados = payload if isinstance(payload, dict) else json.loads(payload)
    mensagem_id = dados.get("mensagem_id")
    if not mensagem_id:
        raise ValueError("payload sem mensagem_id")
    return mensagem_id


def _ler_conteudo(session, tenant_id, mensagem_id, contato):
    """Conteudo da mensagem de entrada do job, so do tenant e do contato do job.

    O filtro por tenant_id e a segunda barreira, alem do RLS. O filtro por contato
    garante que o mensagem_id do payload e da mesma conversa: a FK so garantiria a
    mesma clinica.
    """
    conteudo = session.execute(
        text(
            "SELECT conteudo FROM mensagens "
            "WHERE tenant_id = :t AND id = :id AND contato_telefone = :tel "
            "AND direcao = 'entrada'"
        ),
        {"t": tenant_id, "id": mensagem_id, "tel": contato},
    ).scalar()
    if conteudo is None:
        # Sem ids na mensagem: o worker grava o texto em last_error
        raise MensagemNaoEncontrada(
            "mensagem do job nao encontrada no tenant e contato"
        )
    return conteudo


def _intencoes_para_log(resultado):
    return [
        {
            "categoria": intencao.categoria,
            "subtipo": intencao.subtipo,
            "confianca": intencao.confianca,
        }
        for intencao in resultado.intencoes
    ]


@contextmanager
def _tratar_prazo(travada, job, mensagem_id):
    try:
        # Na última tentativa, o aviso é gravado após desfazer a coleta parcial.
        with travada.session.begin_nested():
            yield
    except PrazoJobEsgotado:
        if job.attempts < job.max_attempts:
            raise
        gravar_saida(
            travada.session, travada.tenant_id, travada.contato_telefone, mensagem_id,
            "atendimento_indisponivel", MENSAGEM_ATENDIMENTO_INDISPONIVEL,
        )
        concluir_job(travada.session, job, erro_permanente="PrazoJobEsgotado")
        log_estruturado.error(
            "job_erro_permanente", tenant_id=travada.tenant_id,
            job_id=job.id, erro="PrazoJobEsgotado",
        )


def _saida(travada, mensagem_id, tipo, conteudo, *, depois_de=None):
    return gravar_saida(
        travada.session, travada.tenant_id, travada.contato_telefone, mensagem_id,
        tipo, conteudo, depois_de=depois_de,
    )


def _urgencia(travada, mensagem_id, agora):
    saida_id = id_saida(travada.tenant_id, mensagem_id, TIPO_URGENCIA)
    repetida = travada.session.execute(
        text(
            "SELECT 1 FROM mensagens WHERE id = :id AND tenant_id = :tenant "
            "AND contato_telefone = :contato AND direcao = 'saida'"
        ),
        {"id": saida_id, "tenant": travada.tenant_id, "contato": travada.contato_telefone},
    ).first()
    _saida(travada, mensagem_id, TIPO_URGENCIA, MENSAGEM_URGENCIA)
    if repetida is None and oferecer_handoff(travada, "urgencia", agora):
        oferta = texto_opcoes_urgencia(travada) if travada.acao else MENSAGEM_OFERTA_AVISO_URGENCIA
        _saida(travada, mensagem_id, "oferta_urgencia", oferta, depois_de=saida_id)
    return saida_id


def _responder_intencao(travada, categoria, conteudo, mensagem_id, cliente, job_id, agora):
    if categoria == CLINICO_BLOQUEADO:
        if travada.acao:
            return f"{MENSAGEM_BLOQUEIO_CLINICO_BASE}\n\n{texto_confirmacao(travada)}"
        oferecer_handoff(travada, "clinico_bloqueado", agora)
        return f"{MENSAGEM_BLOQUEIO_CLINICO_BASE}\n\n{MENSAGEM_OFERTA_HANDOFF}"
    if categoria == ADMINISTRATIVO:
        resposta = responder_duvida(
            travada.session, conteudo, cliente_llm=cliente, tenant_id=travada.tenant_id,
        )
        if resposta.motivo is None and not resposta.parcial:
            return resposta.texto
        texto = (
            resposta.texto.removesuffix("\n\n" + montar_sem_informacao(parcial=True))
            if resposta.parcial else MENSAGEM_SEM_INFORMACAO_BASE
        )
        if travada.acao:
            return f"{texto}\n\n{texto_confirmacao(travada)}"
        oferecer_handoff(travada, "sem_informacao", agora)
        return f"{texto}\n\n{MENSAGEM_OFERTA_HANDOFF}"
    if categoria == AGENDAMENTO or (categoria is None and travada.estado_conversa == COLETANDO_INFO):
        if travada.estado_conversa == ENCERRADA:
            gravar_estado(travada, IDLE)
        if travada.estado_conversa == IDLE and _PEDIDO_NOVO.search(conteudo):
            gravar_estado(travada, COLETANDO_INFO)
        return consultar_no_turno(
            travada, conteudo, mensagem_id, cliente=cliente, job_id=job_id, agora=agora,
        )
    return None


def _agora_utc():
    return datetime.now(timezone.utc)


def processar_mensagem(conexao, job, *, cliente_llm, session_factory=SessionLocal, relogio=_agora_utc):
    """Processa um PROCESS_INBOUND_MESSAGE travando a conversa via sessao app_clinicas.

    `conexao` e a conexao worker_jobs (so para a tabela jobs) e nao e usada aqui
    para escrita de clinica. A conversa (tenant_id, contato_telefone) e
    buscada-ou-criada e travada em app_clinicas, com RLS e app.tenant_id do proprio
    job. O filtro por tenant_id dentro de conversa_travada e a segunda barreira.
    """
    cliente = ClienteComPrazo(cliente_llm)
    contato = _contato_do_payload(job.payload)
    mensagem_id = _mensagem_do_payload(job.payload)
    with conversa_travada(
        job.tenant_id, contato, session_factory=session_factory
    ) as travada, _tratar_prazo(travada, job, mensagem_id):
        conteudo = _ler_conteudo(travada.session, job.tenant_id, mensagem_id, contato)
        agora = relogio()

        # A chamada ao LLM acontece com a conversa travada, na ordem da secao 8.1.
        # Nao ha gravacao de agendamento aqui, entao nenhum lock de agenda fica
        # esperando a rede (ADR 0011).
        inicio = time.perf_counter()
        regra = classificar_so_regra(conteudo)
        urgente = any(intencao.categoria == URGENCIA for intencao in regra.resultado.intencoes)
        if not urgente and not travada.human_mode and travada.estado_conversa != ESCALADA:
            resposta = tratar_confirmacao(travada, conteudo, agora, mensagem_id)
            if resposta:
                _saida(travada, mensagem_id, "confirmacao_pendencia", resposta)
                concluir_job(travada.session, job)
                return
        if travada.human_mode:
            classificacao = regra
        else:
            classificacao = classificar_com_caminho(
                conteudo, cliente_llm=cliente, tenant_id=job.tenant_id
            )
        resultado = classificacao.resultado
        log_estruturado.info(
            "classificacao",
            tenant_id=job.tenant_id,
            job_id=job.id,
            human_mode=travada.human_mode,
            origem=resultado.origem,
            intencoes=_intencoes_para_log(resultado),
            latencia_ms=round((time.perf_counter() - inicio) * 1000),
        )

        decisao = decidir(aplicar_limites(resultado))

        saida_id = None
        categoria = None if decisao.ambiguo else decisao.itens[0].categoria
        if categoria == URGENCIA:
            saida_id = _urgencia(travada, mensagem_id, agora)
        elif not travada.human_mode and travada.estado_conversa != ESCALADA:
            resposta = _responder_intencao(
                travada, categoria, conteudo, mensagem_id, cliente, job.id, agora,
            )
            cliente.conferir()
            if resposta:
                _saida(travada, mensagem_id, "resposta_turno", resposta)

        registro = montar_registro(
            classificacao,
            decisao,
            mensagem_id=mensagem_id,
            job_id=job.id,
            mensagem_saida_id=saida_id,
        )
        if registro is not None:
            gravar_registro(travada.session, job.tenant_id, registro)

        # Conclusao na mesma transacao dos efeitos, antes do commit (ADR 0008)
        concluir_job(travada.session, job)
