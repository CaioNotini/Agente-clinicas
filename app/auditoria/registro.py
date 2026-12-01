"""Registro em log_auditoria das mensagens de urgencia e clinico_bloqueado (tarefa 7.4).

Conteudo da linha no ADR 0013. Resumo:

1. Grava so quando a decisao (intencoes aceitas, ordenadas por decidir()) comeca por
   urgencia ou clinico_bloqueado. Uma intencao abaixo do limite nao grava.
2. Uma linha por mensagem. acao e a categoria tratada primeiro. Com urgencia, a
   decisao so tem ela (ADR 0012).
3. Nunca o texto da mensagem nem o telefone. A linha aponta para a mensagem por
   mensagem_id, e o texto fica so em mensagens, o unico lugar a apagar na exclusao
   do titular (LGPD).
4. criada_em e gravado em UTC pelo proprio INSERT, sem depender do fuso da sessao.
5. A gravacao usa a sessao app_clinicas da conversa travada, com RLS, na mesma
   transacao da conclusao do job (ADR 0008). Nunca worker_jobs (regra 18). O
   tenant_id gravado e o do job, e a policy isolamento_tenant recusa outro.
"""
import json
from typing import Optional

from sqlalchemy import text

from app.classification.classificador import Classificacao
from app.classification.llm import VERSAO_PROMPT
from app.classification.regra import VERSAO_REGRA
from app.classification.resultado import CLINICO_BLOQUEADO, URGENCIA, Decisao, Intencao

CATEGORIAS_AUDITADAS = frozenset({URGENCIA, CLINICO_BLOQUEADO})


def _intencao(intencao: Intencao) -> dict:
    return {
        "categoria": intencao.categoria,
        "subtipo": intencao.subtipo,
        "confianca": intencao.confianca,
    }


def acao_auditada(decisao: Decisao) -> Optional[str]:
    """Categoria auditada tratada primeiro, ou None quando a mensagem nao e auditada."""
    if decisao.ambiguo:
        return None
    primeira = decisao.itens[0].categoria
    return primeira if primeira in CATEGORIAS_AUDITADAS else None


def montar_registro(
    classificacao: Classificacao,
    decisao: Decisao,
    *,
    mensagem_id,
    job_id,
    mensagem_saida_id=None,
) -> Optional[dict]:
    """Linha de auditoria (acao, descricao, dados), ou None se nao ha o que auditar.

    Funcao pura. So recebe codigos e ids, nunca o texto da mensagem.
    mensagem_saida_id e o id da mensagem de urgencia gravada como saida (tarefa
    7.5), ou None quando nenhuma mensagem saiu.
    """
    acao = acao_auditada(decisao)
    if acao is None:
        return None
    resultado = classificacao.resultado
    descricao = (
        f"mensagem classificada como {acao}, origem {resultado.origem}, "
        f"caminho {classificacao.caminho}"
    )
    dados = {
        "mensagem_id": mensagem_id,
        "mensagem_saida_id": mensagem_saida_id,
        "job_id": job_id,
        "origem": resultado.origem,
        "caminho": classificacao.caminho,
        "intencoes": [_intencao(i) for i in resultado.intencoes],
        "decisao": [_intencao(i) for i in decisao.itens],
        "versao": {
            "regra": VERSAO_REGRA,
            "prompt": VERSAO_PROMPT,
            "modelo": classificacao.modelo,
        },
    }
    return {"acao": acao, "descricao": descricao, "dados": dados}


def gravar_registro(session, tenant_id, registro: dict) -> int:
    """Grava a linha na sessao recebida, sem commit. Devolve o id da linha."""
    return session.execute(
        text(
            "INSERT INTO log_auditoria (tenant_id, acao, descricao, dados, criada_em) "
            "VALUES (:t, :acao, :descricao, CAST(:dados AS JSON), "
            "now() AT TIME ZONE 'UTC') RETURNING id"
        ),
        {
            "t": str(tenant_id),
            "acao": registro["acao"],
            "descricao": registro["descricao"],
            "dados": json.dumps(registro["dados"]),
        },
    ).scalar()
