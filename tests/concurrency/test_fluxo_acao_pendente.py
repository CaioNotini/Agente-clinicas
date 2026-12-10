"""Pendências pelo ponto de entrada do worker e com sessões app_clinicas reais."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock

import pytest
from sqlalchemy import text

from app.agenda import servico
from app.agenda.agenda_propria import AgendaPropria
from app.classification.resultado import ADMINISTRATIVO, AGENDAMENTO, CLINICO_BLOQUEADO, PERGUNTA
from app.core import processamento
from app.core.conversas import Coleta, OfertaHandoff, conversa_travada, gravar_estado
from app.core.estados import AGUARDANDO_CONFIRMACAO, COLETANDO_INFO, ESCALADA, IDLE
from app.core.pendencias_conversa import oferecer_handoff, propor_acao
from app.db.database import SessionLocal
from app.jobs.worker import JobCapturado
from app.llm.base import ChamadaFerramenta
from app.mensagens.fixas import (
    CADASTRO_NAO_CONFIGURADO,
    MENSAGEM_CONFIRMACAO_VENCIDA,
    MENSAGEM_CONVENIO_NAO_LOCALIZADO,
    MENSAGEM_HORARIO_OCUPADO,
    MENSAGEM_URGENCIA,
)
from app.tools.agendamento import executar_ferramenta_agenda
from tests.cenarios_etapa5 import AGORA, agendamento_direto, engine_admin, limpar, semear
from tests.concurrency.test_processamento_classificacao import _enfileirar, _gravar_mensagem, _item, _job, _saidas
from tests.llm_falso import ClienteFalso, saida_json


CONTATO = "(00) 90000-0955"
OUTRO = "(00) 90000-0956"
INICIO = AGORA + timedelta(hours=25)


@pytest.fixture
def clinicas():
    clinicas = semear()
    try:
        yield clinicas["equipe"], clinicas["solo"]
    finally:
        limpar(clinicas)


def _sql(comando, **params):
    with engine_admin.begin() as conexao:
        resultado = conexao.execute(text(comando), params)
        return resultado.all() if resultado.returns_rows else None


def _preparar_agenda(clinica, coleta=Coleta("Paciente Fictício")):
    with conversa_travada(clinica["tenant"], CONTATO) as travada:
        gravar_estado(travada, COLETANDO_INFO, coleta=coleta)
        propor_acao(
            travada, "agendar", AGORA, profissional_id=clinica["prof"], servico_id=clinica["serv"],
            inicio=INICIO,
        )


def _capturar(clinica, conteudo, *, mensagem_id=None):
    tenant = clinica["tenant"]
    mensagem_id = mensagem_id or _gravar_mensagem(tenant, CONTATO, conteudo)
    job_id = _enfileirar(tenant, CONTATO, mensagem_id)
    worker_id = f"teste-{job_id}"
    # Marca os dois como capturados para exercitar a segunda barreira, o lock
    # de conversas, independentemente da ordenação que a fila já garante.
    _sql(
        "UPDATE jobs SET status = 'processing', locked_by = :worker, locked_at = now(), attempts = 1 "
        "WHERE id = :id", id=job_id, worker=worker_id,
    )
    return JobCapturado(job_id, tenant, "PROCESS_INBOUND_MESSAGE", {
        "mensagem_id": mensagem_id, "contato_telefone": CONTATO,
    }, 1, 3, worker_id)


def _processar(job, cliente=None, *, agora=AGORA, sessao=SessionLocal):
    processamento.processar_mensagem(
        None, job, cliente_llm=cliente if cliente is not None else ClienteFalso(saida_json()),
        relogio=lambda: agora, session_factory=sessao,
    )


def _agenda(clinica):
    return _sql(
        "SELECT contato_telefone, status, paciente_convenio FROM agendamentos WHERE tenant_id = :t",
        t=clinica["tenant"],
    )


def _estado(clinica):
    return _sql(
        "SELECT estado_conversa, acao_tipo, acao_expira_em, oferta_handoff_motivo, "
        "coleta_paciente_nome FROM conversas WHERE tenant_id = :t AND contato_telefone = :tel",
        t=clinica["tenant"], tel=CONTATO,
    )[0]


def _esperar_bloqueio(bloqueador, bloqueado):
    limite = monotonic() + 2
    while monotonic() < limite:
        if _sql(
            "SELECT :bloqueador = ANY(pg_blocking_pids(:bloqueado))",
            bloqueador=bloqueador, bloqueado=bloqueado,
        )[0][0]:
            return
        sleep(0.01)
    pytest.fail("a segunda sessão não esperou pelo lock da primeira")


def test_dois_sim_em_sessoes_reais_consumem_apenas_uma_vez(clinicas, monkeypatch):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    primeiro, segundo = [_capturar(equipe, "sim") for _ in range(2)]
    entrou, liberar, conectou = Event(), Event(), Event()
    pids = {}
    criar = servico.criar
    cliente1 = Mock()
    cliente2 = ClienteFalso(saida_json())

    def criar_com_barreira(*args, **kwargs):
        entrou.set()
        assert liberar.wait(4)
        return criar(*args, **kwargs)

    def fabrica(indice):
        sessao = SessionLocal()
        pids[indice] = sessao.execute(text("SELECT pg_backend_pid()")).scalar_one()
        if indice == 2:
            conectou.set()
        return sessao

    monkeypatch.setattr(servico, "criar", criar_com_barreira)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futuro1 = executor.submit(_processar, primeiro, cliente1, sessao=lambda: fabrica(1))
        try:
            assert entrou.wait(3)
            futuro2 = executor.submit(_processar, segundo, cliente2, sessao=lambda: fabrica(2))
            assert conectou.wait(3)
            _esperar_bloqueio(pids[1], pids[2])
        finally:
            liberar.set()
        futuro1.result(timeout=4)
        futuro2.result(timeout=4)

    cliente1.completar.assert_not_called()
    assert len(cliente2.chamadas) == 1
    assert _agenda(equipe) == [(CONTATO, "agendado", None)]
    assert _estado(equipe) == (IDLE, None, None, None, None)
    assert _job(primeiro.id).status == _job(segundo.id).status == "done"


def test_convenio_copiado_do_tenant_e_nao_do_texto_do_modelo(clinicas):
    equipe, solo = clinicas
    for clinica, nomes in ((equipe, ["Plano Canônico"]), (solo, ["Plano Canônico", "Plano de Outra Clínica"])):
        for nome in nomes:
            _sql("INSERT INTO convenios (tenant_id, nome) VALUES (:tenant, :nome)", tenant=clinica["tenant"], nome=nome)
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        gravar_estado(travada, COLETANDO_INFO, coleta=Coleta("Paciente Fictício"))
        estrangeiro = ChamadaFerramenta(
            "estrangeiro", "registrar_dados_paciente", {"convenio": "Plano de Outra Clínica"},
        )
        assert executar_ferramenta_agenda(travada, estrangeiro, AGORA) == MENSAGEM_CONVENIO_NAO_LOCALIZADO
        assert travada.coleta.convenio is None
        canonico = ChamadaFerramenta("local", "registrar_dados_paciente", {"convenio": "  PLANO CANÔNICO  "})
        assert executar_ferramenta_agenda(travada, canonico, AGORA) is None
        assert travada.coleta.convenio == "Plano Canônico"
        propor_acao(
            travada, "agendar", AGORA, profissional_id=equipe["prof"], servico_id=equipe["serv"],
            inicio=INICIO,
        )
    _processar(_capturar(equipe, "sim"))
    assert _agenda(equipe) == [(CONTATO, "agendado", "Plano Canônico")]
    assert _agenda(solo) == []


def test_turno_de_agendamento_coleta_e_propoe_antes_de_confirmar(clinicas):
    equipe, _ = clinicas
    _sql(
        "INSERT INTO campos_cadastro (tenant_id, nome_campo, obrigatorio, ordem) "
        "VALUES (:t, 'data_nascimento', false, 1) ON CONFLICT "
        "(tenant_id, nome_campo) DO UPDATE SET obrigatorio = false", t=equipe["tenant"],
    )

    class ClienteComColeta(ClienteFalso):
        def completar(self, **argumentos):
            resposta = super().completar(**argumentos)
            if argumentos.get("esquema_saida"):
                return resposta
            return replace(resposta, chamadas_ferramenta=(
                ChamadaFerramenta("coleta", "registrar_dados_paciente", {"nome": "Paciente Fictício"}),
                ChamadaFerramenta("proposta", "propor_agendamento", {
                    "profissional_id": equipe["prof"], "servico_id": equipe["serv"],
                    "inicio": INICIO.isoformat(),
                }),
            ))

    _processar(
        _capturar(equipe, "Quero agendar uma consulta às 10h"),
        ClienteComColeta(saida_json(_item(AGENDAMENTO, 0.9))),
    )
    assert _agenda(equipe) == []
    assert _estado(equipe)[:2] == (AGUARDANDO_CONFIRMACAO, "agendar")
    assert _saidas(equipe["tenant"])[0].conteudo.startswith("Posso confirmar")
    cliente = Mock()
    _processar(_capturar(equipe, "sim"), cliente)
    cliente.completar.assert_not_called()
    assert _agenda(equipe) == [(CONTATO, "agendado", None)]


@pytest.mark.parametrize("segundos,cria", [(899, True), (901, False)])
def test_prazo_de_agenda_antes_e_depois_dos_15_minutos(clinicas, segundos, cria):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    _processar(_capturar(equipe, "sim"), agora=AGORA + timedelta(seconds=segundos))
    assert bool(_agenda(equipe)) == cria
    if not cria:
        assert _saidas(equipe["tenant"])[0].conteudo == MENSAGEM_CONFIRMACAO_VENCIDA


@pytest.mark.parametrize("segundos,mensagem,abre", [(3599, "sim", True), (3601, "sim", False), (3400, "outra pergunta", False)])
def test_toda_a_hora_de_handoff_segue_a_mesma_regra(clinicas, segundos, mensagem, abre):
    equipe, _ = clinicas
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        oferecer_handoff(travada, "teto_rodadas", AGORA)
    cliente = ClienteFalso(saida_json())
    _processar(_capturar(equipe, mensagem), cliente, agora=AGORA + timedelta(seconds=segundos))
    assert len(cliente.chamadas) == (0 if abre else 1)
    assert _estado(equipe)[0] == (ESCALADA if abre else IDLE)
    assert bool(_sql("SELECT 1 FROM handoffs WHERE tenant_id = :t", t=equipe["tenant"])) == abre


@pytest.mark.parametrize("resposta,abre", [("sim", True), ("não", False)])
def test_cancelamento_fora_da_janela_so_oferece_handoff(clinicas, resposta, abre, monkeypatch):
    equipe, _ = clinicas
    agenda_id = agendamento_direto(equipe["tenant"], equipe["prof"], equipe["serv"], CONTATO, INICIO, INICIO + timedelta(minutes=30))
    espiao = Mock(side_effect=AssertionError("a proposta tentou escrever na agenda"))
    monkeypatch.setattr(AgendaPropria, "cancelar", espiao)
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        executar_ferramenta_agenda(
            travada, ChamadaFerramenta("cancelar", "propor_cancelamento", {"agendamento_id": agenda_id}),
            AGORA,
        )
        assert travada.acao is None and travada.oferta.agendamento_id == agenda_id
    _processar(_capturar(equipe, resposta))
    assert _agenda(equipe) == [(CONTATO, "agendado", None)]
    assert _sql("SELECT motivo, agendamento_id FROM handoffs WHERE tenant_id = :t", t=equipe["tenant"]) == (
        [("cancelamento_fora_janela", agenda_id)] if abre else []
    )
    espiao.assert_not_called()


def test_proposta_recusa_agendamento_de_outro_contato_mesmo_tenant(clinicas):
    equipe, _ = clinicas
    agenda_id = agendamento_direto(equipe["tenant"], equipe["prof"], equipe["serv"], OUTRO, INICIO, INICIO + timedelta(minutes=30))
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        executar_ferramenta_agenda(
            travada, ChamadaFerramenta("cancelar", "propor_cancelamento", {"agendamento_id": agenda_id}),
            AGORA,
        )
        assert travada.acao is None and travada.oferta is None


def test_confirmacao_revalida_vinculo_do_agendamento_com_contato(clinicas):
    equipe, _ = clinicas
    agenda_id = agendamento_direto(
        equipe["tenant"], equipe["prof"], equipe["serv"], OUTRO, INICIO, INICIO + timedelta(minutes=30),
    )
    # Simula uma referência já gravada que a FK por tenant, sozinha, permite.
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        gravar_estado(
            travada, AGUARDANDO_CONFIRMACAO,
            oferta=OfertaHandoff("cancelamento_fora_janela", AGORA, agenda_id),
        )
    _processar(_capturar(equipe, "sim"), Mock())
    assert _estado(equipe) == (IDLE, None, None, None, None)
    assert _agenda(equipe) == [(OUTRO, "agendado", None)]
    assert _sql("SELECT 1 FROM handoffs WHERE tenant_id = :t", t=equipe["tenant"]) == []


def test_sim_com_pedido_de_agendar_na_oferta_nao_executa_agenda(clinicas):
    equipe, _ = clinicas
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        oferecer_handoff(travada, "teto_rodadas", AGORA)
    cliente = ClienteFalso(saida_json())
    _processar(_capturar(equipe, "sim, pode agendar"), cliente)
    assert len(cliente.chamadas) == 1
    assert _agenda(equipe) == []
    assert _estado(equipe) == (IDLE, None, None, None, None)


def test_cadastro_sem_configuracao_oferece_handoff_confirmavel(clinicas):
    equipe, _ = clinicas
    _sql("DELETE FROM campos_cadastro WHERE tenant_id = :t", t=equipe["tenant"])

    class ClienteComProposta(ClienteFalso):
        def completar(self, **argumentos):
            resposta = super().completar(**argumentos)
            if argumentos.get("esquema_saida"):
                return resposta
            return replace(resposta, chamadas_ferramenta=(ChamadaFerramenta(
                "proposta", "propor_agendamento",
                {"profissional_id": equipe["prof"], "servico_id": equipe["serv"], "inicio": INICIO.isoformat()},
            ),))

    _processar(
        _capturar(equipe, "Quero agendar uma consulta"),
        ClienteComProposta(saida_json(_item(AGENDAMENTO, 0.9))),
    )
    assert _estado(equipe)[:4] == (AGUARDANDO_CONFIRMACAO, None, None, "cadastro_nao_configurado")
    assert _saidas(equipe["tenant"])[0].conteudo == CADASTRO_NAO_CONFIGURADO
    _processar(_capturar(equipe, "sim"), Mock())
    assert _estado(equipe)[0] == ESCALADA
    assert _agenda(equipe) == []


def test_propor_substitui_agenda_e_mantem_coleta_sem_escrever_no_provider(clinicas, monkeypatch):
    equipe, _ = clinicas
    _sql(
        "INSERT INTO campos_cadastro (tenant_id, nome_campo, obrigatorio, ordem) "
        "VALUES (:t, 'data_nascimento', false, 1) ON CONFLICT DO NOTHING", t=equipe["tenant"],
    )
    _preparar_agenda(equipe)
    novo_inicio = INICIO + timedelta(minutes=30)
    espiao = Mock(side_effect=AssertionError("a proposta tentou criar um agendamento"))
    monkeypatch.setattr(AgendaPropria, "criar", espiao)
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        resposta = executar_ferramenta_agenda(travada, ChamadaFerramenta(
            "substituicao", "propor_agendamento",
            {"profissional_id": equipe["prof"], "servico_id": equipe["serv"], "inicio": novo_inicio.isoformat()},
        ), AGORA + timedelta(minutes=1))
        assert resposta.startswith("Posso confirmar")
        assert travada.acao.inicio == novo_inicio
        assert travada.acao.expira_em == AGORA + timedelta(minutes=16)
        assert travada.coleta.nome == "Paciente Fictício"
    espiao.assert_not_called()
    assert _agenda(equipe) == []


def test_recusar_aviso_de_urgencia_durante_coleta_limpa_dados(clinicas):
    equipe, _ = clinicas
    with conversa_travada(equipe["tenant"], CONTATO) as travada:
        gravar_estado(travada, COLETANDO_INFO, coleta=Coleta("Paciente Fictício"))
    _processar(_capturar(equipe, "Estou com dor no peito agora."), Mock())
    assert _estado(equipe) == (AGUARDANDO_CONFIRMACAO, None, None, "urgencia", "Paciente Fictício")
    _processar(_capturar(equipe, "não"), Mock())
    assert _estado(equipe) == (IDLE, None, None, None, None)


def test_falha_antes_do_commit_desfaz_efeito_saida_e_consumo(clinicas, monkeypatch):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    job = _capturar(equipe, "sim")
    concluir = processamento.concluir_job
    with monkeypatch.context() as alterar:
        def falhar(sessao, job):
            concluir(sessao, job)
            raise RuntimeError("falha antes do commit")
        alterar.setattr(processamento, "concluir_job", falhar)
        with pytest.raises(RuntimeError, match="antes do commit"):
            _processar(job)
    assert _agenda(equipe) == _saidas(equipe["tenant"]) == []
    assert _estado(equipe)[1] == "agendar"
    assert _job(job.id).status == "processing"
    _processar(job)
    assert len(_agenda(equipe)) == 1


def test_horario_ocupado_durante_a_espera_oferece_outros(clinicas):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    job = _capturar(equipe, "sim")
    conectou = Event()
    pids = {}

    def sessao_concorrente():
        sessao = SessionLocal()
        pids["confirmacao"] = sessao.execute(text("SELECT pg_backend_pid()")).scalar_one()
        conectou.set()
        return sessao

    with ThreadPoolExecutor(max_workers=1) as executor:
        with conversa_travada(equipe["tenant"], OUTRO) as outra:
            servico.criar(
                outra, profissional_id=equipe["prof"], servico_id=equipe["serv"], inicio=INICIO, agora=AGORA,
            )
            bloqueador = outra.session.execute(text("SELECT pg_backend_pid()")).scalar_one()
            futuro = executor.submit(_processar, job, sessao=sessao_concorrente)
            assert conectou.wait(3)
            _esperar_bloqueio(bloqueador, pids["confirmacao"])
        futuro.result(timeout=4)
    assert _agenda(equipe) == [(OUTRO, "agendado", None)]
    assert _saidas(equipe["tenant"])[0].conteudo.startswith(MENSAGEM_HORARIO_OCUPADO)
    assert "Outros horários disponíveis" in _saidas(equipe["tenant"])[0].conteudo


@pytest.mark.parametrize("resposta,minutos,estado,acao,oferta", [
    ("1", 1, ESCALADA, None, None),
    ("2", 1, AGUARDANDO_CONFIRMACAO, "agendar", None),
    ("sim", 1, AGUARDANDO_CONFIRMACAO, "agendar", "urgencia"),
    ("2", 16, IDLE, None, None),
    ("outra mensagem", 1, IDLE, None, None),
])
def test_urgencia_suspende_e_trata_escolha_sem_executar_agenda(
    clinicas, resposta, minutos, estado, acao, oferta,
):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    job = _capturar(equipe, "Sim! Estou com dor no peito agora.")
    cliente = Mock()
    _processar(job, cliente)
    cliente.completar.assert_not_called()
    saidas = _saidas(equipe["tenant"])
    assert len(saidas) == 2 and saidas[0].conteudo == MENSAGEM_URGENCIA
    assert "2 para continuar" in saidas[1].conteudo
    reprocessado = _capturar(equipe, "", mensagem_id=job.payload["mensagem_id"])
    _processar(reprocessado, cliente)
    assert _saidas(equipe["tenant"]) == saidas
    _processar(_capturar(equipe, resposta), agora=AGORA + timedelta(minutes=minutos))
    atual = _estado(equipe)
    assert (atual[0], atual[1], atual[3]) == (estado, acao, oferta)
    assert atual[2] == (AGORA + timedelta(minutes=15) if acao else None)
    assert atual[4] == ("Paciente Fictício" if acao else None)
    assert _agenda(equipe) == []


@pytest.mark.parametrize("categoria", [ADMINISTRATIVO, CLINICO_BLOQUEADO])
def test_bloqueio_ou_sem_informacao_reapresenta_agenda_com_mesma_expiracao(clinicas, categoria):
    equipe, _ = clinicas
    _preparar_agenda(equipe)
    cliente = ClienteFalso(saida_json(_item(categoria, 0.9, PERGUNTA if categoria == CLINICO_BLOQUEADO else None)))
    _processar(_capturar(equipe, "Pergunta fictícia"), cliente)
    assert _estado(equipe) == (
        AGUARDANDO_CONFIRMACAO, "agendar", AGORA + timedelta(minutes=15), None, "Paciente Fictício",
    )
    assert "Posso confirmar" in _saidas(equipe["tenant"])[0].conteudo
