"""Processamento com classificacao (tarefa 7.2): leitura da mensagem, LLM e job.

Roda o caminho real do worker (processar_um) com processar_mensagem e um LLM
falso, sem rede. A leitura da mensagem e a escrita da conversa passam pela conta
app_clinicas, com RLS, e a verificacao do isolamento tambem (regra 19). Os dados
sao criados e removidos com a conta de administracao.

Isolamento: um job so le a mensagem do proprio tenant e do proprio contato. Um
mensagem_id de outra clinica, de outro contato ou de saida leva o job a dead sem
chamar o LLM, entao o conteudo de outra clinica nunca chega ao modelo.
"""
import functools
import json
import uuid
from dataclasses import replace
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from structlog.testing import capture_logs

from app.auditoria.registro import gravar_registro
from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_ERRO_LLM,
    CAMINHO_REGRA_HUMAN_MODE,
    CAMINHO_REGRA_SAIDA_INVALIDA,
    CAMINHO_REGRA_URGENCIA,
)
from app.classification.llm import VERSAO_PROMPT
from app.classification.regra import VERSAO_REGRA
from app.classification.resultado import (
    ADMINISTRATIVO,
    AGENDAMENTO,
    CLINICO_BLOQUEADO,
    ORIGEM_LLM,
    ORIGEM_REGRA,
    PERGUNTA,
    SINTOMA,
    URGENCIA,
)
from app.config import MIGRATION_DATABASE_URL
from app.core import prazo_job, processamento
from app.core.estados import AGUARDANDO_CONFIRMACAO, ESCALADA, IDLE
from app.core.processamento import MensagemNaoEncontrada, processar_mensagem
from app.db.database import SessionLocal
from app.jobs import worker
from app.jobs.worker import JobCapturado, processar_um
from app.llm.base import ChamadaFerramenta
from app.llm.erros import ErroLLMPermanente, ErroLLMTransitorio
from app.mensagens.fixas import (
    MENSAGEM_ATENDIMENTO_INDISPONIVEL,
    MENSAGEM_LIMITE_FERRAMENTAS,
    MENSAGEM_OFERTA_AVISO_URGENCIA,
    MENSAGEM_OFERTA_HANDOFF,
    MENSAGEM_URGENCIA,
)
from app.mensagens.saida import TIPO_URGENCIA, ColisaoIdSaida, gravar_saida, id_saida
from app.tools import turno_disponibilidade
from tests.llm_falso import ClienteFalso, saida_json
from tests.unit.test_classificacao_regra import PERGS_BLOQUEADAS

engine_admin = create_engine(MIGRATION_DATABASE_URL)

CONTATO = "(00) 00000-0002"
OUTRO_CONTATO = "(00) 00000-0003"
CONTEUDO = "Quanto custa a consulta particular?"
URGENTE = "estou com dor no peito agora"


def _criar_clinica(tenant_id):
    with engine_admin.begin() as conexao:
        conexao.execute(
            text("INSERT INTO clinicas (tenant_id, nome, ativo) VALUES (:t, 'Clinica 7.2', true)"),
            {"t": tenant_id},
        )


def _limpar(tenant_id):
    with engine_admin.begin() as conexao:
        for tabela in ("log_auditoria", "handoffs", "jobs", "mensagens", "conversas", "clinicas"):
            conexao.execute(text(f"DELETE FROM {tabela} WHERE tenant_id = :t"), {"t": tenant_id})


def _gravar_mensagem(tenant_id, contato, conteudo, direcao="entrada"):
    mensagem_id = uuid.uuid4().hex
    with engine_admin.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO mensagens (id, tenant_id, contato_telefone, conteudo, direcao) "
                "VALUES (:id, :t, :tel, :c, :d)"
            ),
            {"id": mensagem_id, "t": tenant_id, "tel": contato, "c": conteudo, "d": direcao},
        )
    return mensagem_id


def _enfileirar(tenant_id, contato, mensagem_id):
    payload = json.dumps({"mensagem_id": mensagem_id, "contato_telefone": contato})
    with engine_admin.begin() as conexao:
        return conexao.execute(
            text(
                "INSERT INTO jobs (tenant_id, type, status, payload, contato_telefone, "
                "run_at, attempts, max_attempts) "
                "VALUES (:t, 'PROCESS_INBOUND_MESSAGE', 'pending', CAST(:p AS JSON), :tel, "
                "now(), 0, 3) RETURNING id"
            ),
            {"t": tenant_id, "p": payload, "tel": contato},
        ).scalar()


def _job(job_id):
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT status, attempts, last_error, run_at > now() AS adiado "
                "FROM jobs WHERE id = :id"
            ),
            {"id": job_id},
        ).first()


def _estado_conversa(tenant_id, contato):
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT estado_conversa FROM conversas "
                "WHERE tenant_id = :t AND contato_telefone = :tel"
            ),
            {"t": tenant_id, "tel": contato},
        ).scalar()


def _processar(cliente):
    processamento = functools.partial(processar_mensagem, cliente_llm=cliente)
    return processar_um(uuid.uuid4().hex, processamento=processamento)


@pytest.mark.parametrize("ultima", [False, True])
def test_job_com_prazo_esgotado_tenta_de_novo_ou_grava_indisponibilidade(
    tenant, ultima, monkeypatch,
):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, CONTEUDO))
    if ultima:
        with engine_admin.begin() as conexao:
            conexao.execute(text("UPDATE jobs SET attempts = 2 WHERE id = :id"), {"id": job_id})
    agora = 0
    monkeypatch.setattr(prazo_job, "monotonic", lambda: agora)

    class ClienteLento(ClienteFalso):
        def completar(self, **argumentos):
            nonlocal agora
            agora = prazo_job.PRAZO_SEGUNDOS + 1
            return super().completar(**argumentos)

    cliente = ClienteLento(saida_json(_item(AGENDAMENTO, 0.9)))
    with capture_logs() as logs:
        _processar(cliente)

    job = _job(job_id)
    assert len(cliente.chamadas) == 1
    assert (job.status, job.adiado) == (("dead", False) if ultima else ("pending", True))
    assert [saida.conteudo for saida in _saidas(tenant)] == (
        [MENSAGEM_ATENDIMENTO_INDISPONIVEL] if ultima else []
    )
    assert any(log["event"] == "job_erro_permanente" for log in logs) == ultima


def test_job_conclui_com_oferta_quando_modelo_pede_quarta_rodada(tenant, monkeypatch):
    mensagem_id = _gravar_mensagem(tenant, CONTATO, "Há horários para consulta?")
    job_id = _enfileirar(tenant, CONTATO, mensagem_id)
    servico = turno_disponibilidade.servico
    agenda = Mock(return_value=servico.ResultadoDisponibilidade(servico.DISPONIVEL))
    monkeypatch.setattr(servico, "disponibilidade", agenda)

    class ClienteQueSemprePedeFerramenta(ClienteFalso):
        def completar(self, **argumentos):
            resposta = super().completar(**argumentos)
            if argumentos.get("esquema_saida"):
                return resposta
            chamada = ChamadaFerramenta(
                f"toolu_{len(self.chamadas)}", "verificar_disponibilidade",
                {"profissional_id": 1, "servico_id": 2, "dia": "2027-03-04"},
            )
            return replace(resposta, chamadas_ferramenta=(chamada,))

    cliente = ClienteQueSemprePedeFerramenta(saida_json(_item(AGENDAMENTO, 0.9)))
    _processar(cliente)

    job = _job(job_id)
    assert (job.status, job.attempts, job.adiado) == ("done", 1, False)
    assert [saida.conteudo for saida in _saidas(tenant)] == [MENSAGEM_LIMITE_FERRAMENTAS]
    assert agenda.call_count == 3
    assert agenda.call_args.kwargs["mensagem_id"] == mensagem_id
    travada = agenda.call_args.args[0]
    assert (travada.tenant_id, travada.contato_telefone) == (tenant, CONTATO)
    _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, "sim"))
    aceita = _llm_que_nao_pode_ser_chamado()
    _processar(aceita)
    assert aceita.chamadas == []
    assert _estado_conversa(tenant, CONTATO) == ESCALADA
    with engine_admin.begin() as conexao:
        assert conexao.execute(
            text("SELECT motivo FROM handoffs WHERE tenant_id = :t"), {"t": tenant},
        ).scalar_one() == "teto_rodadas"


@pytest.fixture
def tenant():
    tenant_id = str(uuid.uuid4())
    _criar_clinica(tenant_id)
    yield tenant_id
    _limpar(tenant_id)


@pytest.fixture
def dois_tenants():
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    _criar_clinica(a)
    _criar_clinica(b)
    yield a, b
    _limpar(a)
    _limpar(b)


def _item(categoria, confianca, subtipo=None):
    return {"categoria": categoria, "subtipo": subtipo, "confianca": confianca}


# --- caminho feliz ---------------------------------------------------------


def test_classifica_a_mensagem_do_job_e_conclui_conforme_o_fluxo(tenant):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, CONTEUDO))
    cliente = ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9)))

    with capture_logs() as logs:
        job = _processar(cliente)

    assert job.id == job_id
    assert _job(job_id).status == "done"
    assert _estado_conversa(tenant, CONTATO) == AGUARDANDO_CONFIRMACAO

    # O LLM recebeu o conteudo da mensagem do job, e so ele
    assert len(cliente.chamadas) == 2
    assert cliente.chamadas[0]["mensagens"] == [{"role": "user", "content": CONTEUDO}]
    assert cliente.chamadas[0]["tenant_id"] == tenant

    eventos = [log for log in logs if log["event"] == "classificacao"]
    assert len(eventos) == 1
    evento = eventos[0]
    assert evento["log_level"] == "info"
    assert evento["tenant_id"] == tenant
    assert evento["job_id"] == job_id
    assert evento["origem"] == ORIGEM_LLM
    assert evento["intencoes"] == [
        {"categoria": ADMINISTRATIVO, "subtipo": None, "confianca": 0.9}
    ]
    assert isinstance(evento["latencia_ms"], int)
    # Sem conteudo nem telefone no log
    assert CONTEUDO not in repr(logs)
    assert CONTATO not in repr(logs)


def test_urgencia_da_regra_conclui_sem_chamar_o_llm(tenant):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, URGENTE))
    cliente = ClienteFalso(erro=ErroLLMTransitorio("nao deveria ser chamado"))

    with capture_logs() as logs:
        _processar(cliente)

    assert cliente.chamadas == []
    assert _job(job_id).status == "done"
    evento = next(log for log in logs if log["event"] == "classificacao")
    assert evento["origem"] == ORIGEM_REGRA
    assert {"categoria": "urgencia", "subtipo": None, "confianca": None} in evento["intencoes"]
    assert URGENTE not in repr(logs)


# --- erros do LLM ----------------------------------------------------------


def test_erro_transitorio_devolve_o_job_a_pending_com_backoff(tenant):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, CONTEUDO))

    _processar(ClienteFalso(erro=ErroLLMTransitorio("503")))

    linha = _job(job_id)
    assert linha.status == "pending"
    assert linha.attempts == 1
    assert linha.adiado


def test_erro_permanente_usa_a_regra_e_o_job_conclui(tenant):
    """Parte do C13: a chave revogada nao leva mais cada mensagem a dead."""
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, CONTEUDO))

    with capture_logs() as logs:
        _processar(ClienteFalso(erro=ErroLLMPermanente("401")))

    assert _job(job_id).status == "done"
    assert [log for log in logs if log["event"] == "classificacao_llm_erro_permanente"]
    evento = next(log for log in logs if log["event"] == "classificacao")
    assert evento["origem"] == ORIGEM_REGRA
    assert evento["intencoes"] == [
        {"categoria": ADMINISTRATIVO, "subtipo": None, "confianca": None}
    ]


# --- isolamento e mensagem do proprio contato ------------------------------


def test_mensagem_de_outra_clinica_nao_e_lida(dois_tenants):
    """Job da clinica A com o mensagem_id de uma mensagem da clinica B."""
    tenant_a, tenant_b = dois_tenants
    id_de_b = _gravar_mensagem(tenant_b, CONTATO, "conteudo da clinica B")
    job_id = _enfileirar(tenant_a, CONTATO, id_de_b)
    cliente = ClienteFalso(saida_json())

    _processar(cliente)

    linha = _job(job_id)
    assert linha.status == "dead"
    assert "MensagemNaoEncontrada" in linha.last_error
    assert id_de_b not in linha.last_error
    assert cliente.chamadas == []
    # A transacao foi desfeita: nem a conversa ficou criada em A
    assert _estado_conversa(tenant_a, CONTATO) is None


def test_sem_rls_o_filtro_de_tenant_impede_a_leitura(dois_tenants):
    """Segunda barreira (ADR 0002): o filtro explicito de tenant_id na leitura.

    Com o RLS ativo, a policy ja esconde a mensagem de B e o filtro nao muda o
    resultado. So uma sessao sem RLS mostra se o filtro existe, por isso a sessao da
    conversa aqui e da conta de administracao, que ignora o RLS. Este teste verifica
    o filtro, nao o RLS. O isolamento pelo RLS e verificado com app_clinicas em
    test_mensagem_de_outra_clinica_nao_e_lida (regra 19).
    """
    tenant_a, tenant_b = dois_tenants
    id_de_b = _gravar_mensagem(tenant_b, CONTATO, "conteudo da clinica B")
    job = JobCapturado(
        id=0,
        tenant_id=tenant_a,
        type="PROCESS_INBOUND_MESSAGE",
        payload={"mensagem_id": id_de_b, "contato_telefone": CONTATO},
        attempts=1,
        max_attempts=3,
    )
    cliente = ClienteFalso(saida_json())

    with pytest.raises(MensagemNaoEncontrada):
        processar_mensagem(
            None,
            job,
            cliente_llm=cliente,
            session_factory=sessionmaker(bind=engine_admin),
        )
    assert cliente.chamadas == []


def test_mensagem_de_outro_contato_da_mesma_clinica_nao_e_lida(tenant):
    id_outro = _gravar_mensagem(tenant, OUTRO_CONTATO, "conteudo de outro contato")
    job_id = _enfileirar(tenant, CONTATO, id_outro)
    cliente = ClienteFalso(saida_json())

    _processar(cliente)

    assert _job(job_id).status == "dead"
    assert cliente.chamadas == []


def test_mensagem_de_saida_nao_e_classificada(tenant):
    id_saida = _gravar_mensagem(tenant, CONTATO, "resposta do agente", direcao="saida")
    job_id = _enfileirar(tenant, CONTATO, id_saida)
    cliente = ClienteFalso(saida_json())

    _processar(cliente)

    assert _job(job_id).status == "dead"
    assert cliente.chamadas == []


def test_mensagem_inexistente_vai_para_dead_na_primeira_falha(tenant):
    job_id = _enfileirar(tenant, CONTATO, uuid.uuid4().hex)

    _processar(ClienteFalso(saida_json()))

    linha = _job(job_id)
    assert linha.status == "dead"
    assert linha.attempts == 1


# --- ligacao no main() do worker -------------------------------------------


def test_main_cria_o_cliente_pela_fabrica_e_o_injeta_no_processamento(monkeypatch):
    cliente = ClienteFalso(saida_json())
    recebido = {}
    monkeypatch.setattr(worker, "criar_cliente_llm", lambda: cliente)
    monkeypatch.setattr(worker, "rodar", lambda processamento: recebido.update(p=processamento))

    worker.main()

    processamento = recebido["p"]
    assert processamento.func is processar_mensagem
    assert processamento.keywords == {"cliente_llm": cliente}


def test_main_sem_configuracao_do_llm_nao_roda_o_laco(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    rodou = []
    monkeypatch.setattr(worker, "rodar", lambda processamento: rodou.append(True))

    with pytest.raises(RuntimeError):
        worker.main()
    assert rodou == []


# --- auditoria (tarefa 7.4, ADR 0013) --------------------------------------

CLINICO = "posso tomar ibuprofeno junto com o remedio da pressao?"


def _auditoria(tenant_id):
    """Linhas de log_auditoria do tenant, lidas pela conta de administracao."""
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT tenant_id, acao, descricao, dados, criada_em, "
                "now() AT TIME ZONE 'UTC' AS agora_utc "
                "FROM log_auditoria WHERE tenant_id = :t ORDER BY id"
            ),
            {"t": tenant_id},
        ).all()


def _contar_como_app_clinicas(tenant_da_sessao):
    """Linhas visiveis pela conta app_clinicas com app.tenant_id da sessao (regra 19)."""
    session = SessionLocal()
    try:
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": tenant_da_sessao},
        )
        return session.execute(text("SELECT COUNT(*) FROM log_auditoria")).scalar()
    finally:
        session.rollback()
        session.close()


def _processar_e_auditar(tenant_id, conteudo, cliente):
    mensagem_id = _gravar_mensagem(tenant_id, CONTATO, conteudo)
    job_id = _enfileirar(tenant_id, CONTATO, mensagem_id)
    _processar(cliente)
    assert _job(job_id).status == "done"
    return mensagem_id, job_id, _auditoria(tenant_id)


def test_urgencia_da_regra_grava_uma_linha_autoexplicativa(tenant):
    mensagem_id, job_id, linhas = _processar_e_auditar(
        tenant,
        URGENTE,
        ClienteFalso(erro=ErroLLMTransitorio("nao deveria ser chamado")),
    )

    assert len(linhas) == 1
    linha = linhas[0]
    assert str(linha.tenant_id) == tenant
    assert linha.acao == URGENCIA
    assert linha.dados["mensagem_id"] == mensagem_id
    assert linha.dados["job_id"] == job_id
    assert linha.dados["origem"] == ORIGEM_REGRA
    assert linha.dados["caminho"] == CAMINHO_REGRA_URGENCIA
    assert linha.dados["decisao"] == [
        {"categoria": URGENCIA, "subtipo": None, "confianca": None}
    ]
    assert linha.dados["versao"] == {
        "regra": VERSAO_REGRA,
        "prompt": VERSAO_PROMPT,
        "modelo": None,
    }
    # Sem texto nem telefone na linha
    assert URGENTE not in repr(linha)
    assert CONTATO not in repr(linha)


def test_clinico_do_llm_grava_subtipo_confianca_e_modelo(tenant):
    cliente = ClienteFalso(saida_json(_item(CLINICO_BLOQUEADO, 0.9, PERGUNTA)))

    _, _, linhas = _processar_e_auditar(tenant, "isso e normal?", cliente)

    assert len(linhas) == 1
    linha = linhas[0]
    assert linha.acao == CLINICO_BLOQUEADO
    assert linha.dados["origem"] == ORIGEM_LLM
    assert linha.dados["caminho"] == CAMINHO_LLM
    assert linha.dados["decisao"] == [
        {"categoria": CLINICO_BLOQUEADO, "subtipo": PERGUNTA, "confianca": 0.9}
    ]
    assert linha.dados["versao"]["modelo"] == "modelo-teste"
    assert linha.dados["versao"]["prompt"] == VERSAO_PROMPT


def test_urgencia_do_llm_descarta_as_demais_na_decisao(tenant):
    cliente = ClienteFalso(
        saida_json(_item(URGENCIA, 0.8), _item(CLINICO_BLOQUEADO, 0.9, SINTOMA))
    )

    _, _, linhas = _processar_e_auditar(tenant, "me sinto estranho", cliente)

    assert [linha.acao for linha in linhas] == [URGENCIA]
    assert [i["categoria"] for i in linhas[0].dados["decisao"]] == [URGENCIA]
    assert len(linhas[0].dados["intencoes"]) == 2


def test_clinico_com_administrativo_grava_uma_linha_na_ordem_da_decisao(tenant):
    cliente = ClienteFalso(
        saida_json(_item(ADMINISTRATIVO, 0.9), _item(CLINICO_BLOQUEADO, 0.8, SINTOMA))
    )

    _, _, linhas = _processar_e_auditar(tenant, "quanto custa? estou com dor", cliente)

    assert len(linhas) == 1
    assert linhas[0].acao == CLINICO_BLOQUEADO
    assert [i["categoria"] for i in linhas[0].dados["decisao"]] == [
        CLINICO_BLOQUEADO,
        ADMINISTRATIVO,
    ]


@pytest.mark.parametrize(
    "saida",
    [
        saida_json(_item(ADMINISTRATIVO, 0.9)),
        saida_json(_item(AGENDAMENTO, 0.9)),
        saida_json(),
        # Abaixo do limite de 0,5: a decisao fica ambiguo
        saida_json(_item(CLINICO_BLOQUEADO, 0.49, SINTOMA)),
        saida_json(_item(URGENCIA, 0.49)),
    ],
    ids=["administrativo", "agendamento", "vazia", "clinico_abaixo", "urgencia_abaixo"],
)
def test_mensagem_fora_do_escopo_nao_grava(tenant, saida):
    _, _, linhas = _processar_e_auditar(tenant, "oi", ClienteFalso(saida))

    assert linhas == []


def test_erro_permanente_do_llm_audita_pelo_resultado_da_regra(tenant):
    _, _, linhas = _processar_e_auditar(
        tenant, CLINICO, ClienteFalso(erro=ErroLLMPermanente("401"))
    )

    assert len(linhas) == 1
    assert linhas[0].acao == CLINICO_BLOQUEADO
    assert linhas[0].dados["origem"] == ORIGEM_REGRA
    assert linhas[0].dados["caminho"] == CAMINHO_REGRA_ERRO_LLM
    assert linhas[0].dados["versao"]["modelo"] is None


def test_saida_invalida_audita_pela_regra_com_o_modelo_que_respondeu(tenant):
    _, _, linhas = _processar_e_auditar(tenant, CLINICO, ClienteFalso("nao e json"))

    assert len(linhas) == 1
    assert linhas[0].dados["caminho"] == CAMINHO_REGRA_SAIDA_INVALIDA
    assert linhas[0].dados["versao"]["modelo"] == "modelo-teste"


@pytest.mark.parametrize(
    "pergunta, categoria", PERGS_BLOQUEADAS, ids=[f"perg{n}" for n in range(1, 14)]
)
def test_perguntas_bloqueadas_sao_auditadas_com_o_llm_fora(tenant, pergunta, categoria):
    """As 13 perguntas de pergs_bloqueadas.md, com o LLM em erro permanente.

    Sem o rotulo do LLM falso, a linha depende so da regra real e do processamento.
    """
    cliente = ClienteFalso(erro=ErroLLMPermanente("401"))

    _, _, linhas = _processar_e_auditar(tenant, pergunta, cliente)

    assert [linha.acao for linha in linhas] == [categoria]
    if categoria == URGENCIA:
        assert cliente.chamadas == []
        assert linhas[0].dados["caminho"] == CAMINHO_REGRA_URGENCIA
    else:
        assert linhas[0].dados["caminho"] == CAMINHO_REGRA_ERRO_LLM


def test_log_estruturado_nao_tem_texto_nem_telefone_quando_audita(tenant):
    cliente = ClienteFalso(saida_json(_item(CLINICO_BLOQUEADO, 0.9, PERGUNTA)))

    with capture_logs() as logs:
        _, _, linhas = _processar_e_auditar(tenant, CLINICO, cliente)

    assert len(linhas) == 1
    assert CLINICO not in repr(logs)
    assert CONTATO not in repr(logs)


# --- transacao, conta e fuso ------------------------------------------------


def test_falha_antes_do_commit_nao_deixa_linha_e_o_retry_nao_duplica(
    tenant, monkeypatch
):
    """A linha e a conclusao do job sao confirmadas juntas (ADR 0008)."""
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, URGENTE))
    concluir_original = processamento.concluir_job

    def concluir_quebrado(session, job):
        raise RuntimeError("falha simulada depois da gravacao da auditoria")

    monkeypatch.setattr(processamento, "concluir_job", concluir_quebrado)
    _processar(ClienteFalso())

    assert _job(job_id).status == "pending"
    assert _auditoria(tenant) == []

    # Retry: o backoff adiou o run_at, e o teste o traz para agora
    monkeypatch.setattr(processamento, "concluir_job", concluir_original)
    with engine_admin.begin() as conexao:
        conexao.execute(
            text("UPDATE jobs SET run_at = now() WHERE id = :id"), {"id": job_id}
        )
    _processar(ClienteFalso())

    assert _job(job_id).status == "done"
    assert len(_auditoria(tenant)) == 1


def test_a_linha_e_gravada_pela_conta_app_clinicas(tenant, monkeypatch):
    contas = []
    gravar_original = processamento.gravar_registro

    def gravar_espiao(session, tenant_id, registro):
        contas.append(session.execute(text("SELECT current_user")).scalar())
        return gravar_original(session, tenant_id, registro)

    monkeypatch.setattr(processamento, "gravar_registro", gravar_espiao)
    _processar_e_auditar(tenant, URGENTE, ClienteFalso())

    assert contas == ["app_clinicas"]


def test_criada_em_e_utc_mesmo_com_a_sessao_em_outro_fuso(tenant):
    """Com a sessao em Sao Paulo, um now() sem conversao gravaria 3 h a menos."""

    def sessao_em_sao_paulo():
        session = SessionLocal()
        # Local a transacao: nao vaza para outra sessao do pool
        session.execute(
            text("SELECT set_config('TimeZone', 'America/Sao_Paulo', true)")
        )
        return session

    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, URGENTE))
    processamento_sp = functools.partial(
        processar_mensagem,
        cliente_llm=ClienteFalso(),
        session_factory=sessao_em_sao_paulo,
    )
    processar_um(uuid.uuid4().hex, processamento=processamento_sp)

    assert _job(job_id).status == "done"
    linha = _auditoria(tenant)[0]
    assert abs((linha.agora_utc - linha.criada_em).total_seconds()) < 60


# --- isolamento -------------------------------------------------------------


def test_linha_fica_so_no_tenant_do_job_vista_pela_app_clinicas(dois_tenants):
    tenant_a, tenant_b = dois_tenants

    _processar_e_auditar(tenant_a, URGENTE, ClienteFalso())

    assert _contar_como_app_clinicas(tenant_a) == 1
    assert _contar_como_app_clinicas(tenant_b) == 0


def test_policy_recusa_gravar_com_tenant_diferente_da_sessao(dois_tenants):
    tenant_a, tenant_b = dois_tenants
    registro = {"acao": URGENCIA, "descricao": "teste", "dados": {"mensagem_id": "x"}}
    session = SessionLocal()
    try:
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_a}
        )
        with pytest.raises(DBAPIError) as erro:
            gravar_registro(session, tenant_b, registro)
        # 42501: recusado pelo WITH CHECK da policy isolamento_tenant
        assert erro.value.orig.pgcode == "42501"
    finally:
        session.rollback()
        session.close()

    assert _auditoria(tenant_a) == []
    assert _auditoria(tenant_b) == []


def test_sem_rls_a_linha_usa_o_tenant_do_job(dois_tenants, monkeypatch):
    """Sem RLS (conta de administracao), o tenant gravado vem do job, nao da policy.

    Verifica o codigo, nao o RLS. O RLS e verificado com app_clinicas nos testes
    acima (regra 19). O job e ficticio, entao a conclusao e trocada por nada.
    """
    tenant_a, tenant_b = dois_tenants
    mensagem_id = _gravar_mensagem(tenant_a, CONTATO, URGENTE)
    job = JobCapturado(
        id=0,
        tenant_id=tenant_a,
        type="PROCESS_INBOUND_MESSAGE",
        payload={"mensagem_id": mensagem_id, "contato_telefone": CONTATO},
        attempts=1,
        max_attempts=3,
    )
    monkeypatch.setattr(processamento, "concluir_job", lambda session, job: None)

    processar_mensagem(
        None,
        job,
        cliente_llm=ClienteFalso(),
        session_factory=sessionmaker(bind=engine_admin),
    )

    assert [linha.acao for linha in _auditoria(tenant_a)] == [URGENCIA]
    assert _auditoria(tenant_b) == []


# --- mensagem de urgencia e human_mode (tarefa 7.5) ------------------------

ADMINISTRATIVA = "Quanto custa a consulta particular?"


def _criar_conversa(tenant_id, human_mode, estado=IDLE):
    with engine_admin.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO conversas (tenant_id, contato_telefone, estado_conversa, "
                "human_mode) VALUES (:t, :tel, :e, :h)"
            ),
            {"t": tenant_id, "tel": CONTATO, "e": estado, "h": human_mode},
        )


def _conversa(tenant_id):
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT estado_conversa, human_mode FROM conversas "
                "WHERE tenant_id = :t AND contato_telefone = :tel"
            ),
            {"t": tenant_id, "tel": CONTATO},
        ).first()


def _saidas(tenant_id):
    """Mensagens de saida do tenant, lidas pela conta de administracao."""
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT id, tenant_id, contato_telefone, conteudo FROM mensagens "
                "WHERE tenant_id = :t AND direcao = 'saida' ORDER BY criada_em"
            ),
            {"t": tenant_id},
        ).all()


def _contar_saidas_como_app_clinicas(tenant_da_sessao):
    """Saidas visiveis pela conta app_clinicas com app.tenant_id da sessao (regra 19)."""
    session = SessionLocal()
    try:
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": tenant_da_sessao},
        )
        return session.execute(
            text("SELECT COUNT(*) FROM mensagens WHERE direcao = 'saida'")
        ).scalar()
    finally:
        session.rollback()
        session.close()


def _llm_que_nao_pode_ser_chamado():
    return ClienteFalso(erro=ErroLLMTransitorio("nao deveria ser chamado"))


def test_urgencia_grava_a_mensagem_fixa_como_saida(tenant):
    mensagem_id, _, linhas = _processar_e_auditar(
        tenant, URGENTE, _llm_que_nao_pode_ser_chamado()
    )

    saidas = _saidas(tenant)
    assert [s.conteudo for s in saidas] == [MENSAGEM_URGENCIA, MENSAGEM_OFERTA_AVISO_URGENCIA]
    saida = saidas[0]
    assert saida.id == id_saida(tenant, mensagem_id, TIPO_URGENCIA)
    assert str(saida.tenant_id) == tenant
    assert saida.contato_telefone == CONTATO
    assert saida.conteudo == MENSAGEM_URGENCIA
    # A auditoria aponta para a saida
    assert linhas[0].dados["mensagem_saida_id"] == saida.id


def test_urgencia_so_do_llm_tambem_grava_a_saida(tenant):
    cliente = ClienteFalso(saida_json(_item(URGENCIA, 0.8), _item(ADMINISTRATIVO, 0.9)))

    _processar_e_auditar(tenant, "me sinto estranho", cliente)

    assert [s.conteudo for s in _saidas(tenant)] == [MENSAGEM_URGENCIA, MENSAGEM_OFERTA_AVISO_URGENCIA]


@pytest.mark.parametrize(
    "saida,oferta",
    [
        (saida_json(_item(CLINICO_BLOQUEADO, 0.9, PERGUNTA)), True),
        (saida_json(_item(ADMINISTRATIVO, 0.9)), True),
        (saida_json(_item(URGENCIA, 0.49)), False),
        (saida_json(), False),
    ],
    ids=["clinico", "administrativo", "urgencia_abaixo", "ambiguo"],
)
def test_oferta_clinica_ou_administrativa_sem_urgencia(tenant, saida, oferta):
    _processar_e_auditar(tenant, "oi", ClienteFalso(saida))

    saidas = _saidas(tenant)
    if oferta:
        assert len(saidas) == 1
        assert saidas[0].conteudo.endswith(MENSAGEM_OFERTA_HANDOFF)
    else:
        assert saidas == []


def test_human_mode_urgencia_sai_pela_regra_sem_chamar_o_llm(tenant):
    _criar_conversa(tenant, human_mode=True)
    cliente = _llm_que_nao_pode_ser_chamado()

    _, _, linhas = _processar_e_auditar(tenant, URGENTE, cliente)

    assert cliente.chamadas == []
    assert [s.conteudo for s in _saidas(tenant)] == [MENSAGEM_URGENCIA]
    assert linhas[0].acao == URGENCIA
    assert linhas[0].dados["caminho"] == CAMINHO_REGRA_HUMAN_MODE
    # human_mode e estado intactos
    assert _conversa(tenant) == (IDLE, True)


def test_human_mode_sem_urgencia_nao_sai_nada_nem_chama_o_llm(tenant):
    _criar_conversa(tenant, human_mode=True)
    cliente = _llm_que_nao_pode_ser_chamado()

    with capture_logs() as logs:
        _, _, linhas = _processar_e_auditar(tenant, ADMINISTRATIVA, cliente)

    assert cliente.chamadas == []
    assert _saidas(tenant) == []
    assert linhas == []
    evento = next(log for log in logs if log["event"] == "classificacao")
    assert evento["human_mode"] is True
    assert evento["origem"] == ORIGEM_REGRA


def test_human_mode_clinico_da_regra_e_auditado_sem_saida(tenant):
    _criar_conversa(tenant, human_mode=True)
    cliente = _llm_que_nao_pode_ser_chamado()

    _, _, linhas = _processar_e_auditar(tenant, CLINICO, cliente)

    assert cliente.chamadas == []
    assert _saidas(tenant) == []
    assert [linha.acao for linha in linhas] == [CLINICO_BLOQUEADO]
    assert linhas[0].dados["caminho"] == CAMINHO_REGRA_HUMAN_MODE
    assert linhas[0].dados["mensagem_saida_id"] is None


@pytest.mark.parametrize(
    "pergunta",
    [p for p, c in PERGS_BLOQUEADAS if c == URGENCIA],
    ids=[f"urgencia{n}" for n in range(1, 6)],
)
def test_urgencias_bloqueadas_saem_com_human_mode(tenant, pergunta):
    _criar_conversa(tenant, human_mode=True)
    cliente = _llm_que_nao_pode_ser_chamado()

    _processar_e_auditar(tenant, pergunta, cliente)

    assert cliente.chamadas == []
    assert [s.conteudo for s in _saidas(tenant)] == [MENSAGEM_URGENCIA]


@pytest.mark.parametrize(
    "estado, human_mode",
    [(IDLE, False), (AGUARDANDO_CONFIRMACAO, False), (ESCALADA, True)],
)
def test_urgencia_abre_oferta_quando_a_conversa_permite(tenant, estado, human_mode):
    _criar_conversa(tenant, human_mode=human_mode, estado=estado)

    _processar_e_auditar(tenant, URGENTE, ClienteFalso())

    assert len(_saidas(tenant)) == (1 if human_mode else 2)
    assert _conversa(tenant) == (estado if human_mode else AGUARDANDO_CONFIRMACAO, human_mode)


def test_falha_antes_do_commit_nao_deixa_saidas_e_o_retry_grava_as_duas(tenant, monkeypatch):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, URGENTE))
    concluir_original = processamento.concluir_job

    def concluir_quebrado(session, job):
        raise RuntimeError("falha simulada depois da gravacao da saida")

    monkeypatch.setattr(processamento, "concluir_job", concluir_quebrado)
    _processar(ClienteFalso())

    assert _job(job_id).status == "pending"
    assert _saidas(tenant) == []

    monkeypatch.setattr(processamento, "concluir_job", concluir_original)
    with engine_admin.begin() as conexao:
        conexao.execute(
            text("UPDATE jobs SET run_at = now() WHERE id = :id"), {"id": job_id}
        )
    _processar(ClienteFalso())

    assert _job(job_id).status == "done"
    assert [s.conteudo for s in _saidas(tenant)] == [MENSAGEM_URGENCIA, MENSAGEM_OFERTA_AVISO_URGENCIA]


def test_mesma_mensagem_processada_duas_vezes_nao_duplica_saidas(tenant):
    """Dois jobs para a mesma mensagem de entrada: o id deterministico da saida
    impede a segunda mensagem ao paciente. A auditoria registra os dois
    processamentos."""
    mensagem_id = _gravar_mensagem(tenant, CONTATO, URGENTE)
    primeiro = _enfileirar(tenant, CONTATO, mensagem_id)
    _processar(ClienteFalso())
    segundo = _enfileirar(tenant, CONTATO, mensagem_id)
    _processar(ClienteFalso())

    assert _job(primeiro).status == "done"
    assert _job(segundo).status == "done"
    assert [s.conteudo for s in _saidas(tenant)] == [MENSAGEM_URGENCIA, MENSAGEM_OFERTA_AVISO_URGENCIA]
    assert len(_auditoria(tenant)) == 2


def test_saidas_de_tipos_diferentes_para_a_mesma_entrada_nao_colidem(tenant):
    """Na 9.5 a mesma entrada gera a urgencia e depois a oferta de aviso. As duas
    saidas precisam coexistir, e repetir um tipo nao grava de novo. Gravado e
    lido pela conta app_clinicas."""
    mensagem_id = _gravar_mensagem(tenant, CONTATO, URGENTE)
    session = SessionLocal()
    try:
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant}
        )
        ids = [
            gravar_saida(session, tenant, CONTATO, mensagem_id, tipo, texto)
            for tipo, texto in [
                (TIPO_URGENCIA, MENSAGEM_URGENCIA),
                ("oferta_aviso_urgencia", "texto da oferta"),
                (TIPO_URGENCIA, MENSAGEM_URGENCIA),
            ]
        ]
        session.commit()
    finally:
        session.close()

    assert ids[0] != ids[1]
    assert ids[0] == ids[2]
    assert sorted(s.id for s in _saidas(tenant)) == sorted({ids[0], ids[1]})
    assert _contar_saidas_como_app_clinicas(tenant) == 2


def _ocupar_id(tenant_id, linha_id, contato, conteudo, direcao):
    """Grava, pela conta de administracao, uma linha com um id escolhido."""
    with engine_admin.begin() as conexao:
        conexao.execute(
            text(
                "INSERT INTO mensagens (id, tenant_id, contato_telefone, conteudo, direcao) "
                "VALUES (:id, :t, :tel, :c, :d)"
            ),
            {
                "id": linha_id,
                "t": tenant_id,
                "tel": contato,
                "c": conteudo,
                "d": direcao,
            },
        )


def _mensagem(linha_id):
    with engine_admin.connect() as conexao:
        return conexao.execute(
            text(
                "SELECT tenant_id, contato_telefone, conteudo, direcao FROM mensagens "
                "WHERE id = :id"
            ),
            {"id": linha_id},
        ).first()


def test_id_da_saida_ocupado_em_outra_clinica_leva_o_job_a_dead(dois_tenants):
    """O conflito da chave primaria e checado entre todas as clinicas. Sem a
    conferencia, o INSERT nao gravaria nada e o job terminaria done sem a saida."""
    tenant_a, tenant_b = dois_tenants
    mensagem_id = _gravar_mensagem(tenant_a, CONTATO, URGENTE)
    saida_id = id_saida(tenant_a, mensagem_id, TIPO_URGENCIA)
    _ocupar_id(tenant_b, saida_id, CONTATO, MENSAGEM_URGENCIA, "saida")
    job_id = _enfileirar(tenant_a, CONTATO, mensagem_id)

    _processar(ClienteFalso())

    linha = _job(job_id)
    assert linha.status == "dead"
    assert linha.attempts == 1
    assert "ColisaoIdSaida" in linha.last_error
    assert _saidas(tenant_a) == []
    assert _auditoria(tenant_a) == []
    # A linha da outra clinica fica como estava
    assert str(_mensagem(saida_id).tenant_id) == tenant_b


@pytest.mark.parametrize(
    "contato, conteudo, direcao",
    [
        (CONTATO, MENSAGEM_URGENCIA, "entrada"),
        (OUTRO_CONTATO, MENSAGEM_URGENCIA, "saida"),
        (CONTATO, "outro texto", "saida"),
    ],
    ids=["entrada", "outro_contato", "outro_conteudo"],
)
def test_id_da_saida_ocupado_por_outra_mensagem_da_clinica_leva_o_job_a_dead(
    tenant, contato, conteudo, direcao
):
    """Cada caso difere da saida esperada em um campo so."""
    mensagem_id = _gravar_mensagem(tenant, CONTATO, URGENTE)
    saida_id = id_saida(tenant, mensagem_id, TIPO_URGENCIA)
    _ocupar_id(tenant, saida_id, contato, conteudo, direcao)
    job_id = _enfileirar(tenant, CONTATO, mensagem_id)

    _processar(ClienteFalso())

    assert _job(job_id).status == "dead"
    assert _auditoria(tenant) == []
    assert tuple(_mensagem(saida_id))[1:] == (contato, conteudo, direcao)


def test_sem_rls_saida_igual_em_outra_clinica_nao_passa_pela_desta(
    dois_tenants, monkeypatch
):
    """Verifica o filtro de tenant da conferencia, nao o RLS (regra 19). A linha
    da clinica B tem o id, o contato e o conteudo que a saida da A teria."""
    tenant_a, tenant_b = dois_tenants
    mensagem_id = _gravar_mensagem(tenant_a, CONTATO, URGENTE)
    saida_id = id_saida(tenant_a, mensagem_id, TIPO_URGENCIA)
    _ocupar_id(tenant_b, saida_id, CONTATO, MENSAGEM_URGENCIA, "saida")
    job = JobCapturado(
        id=0,
        tenant_id=tenant_a,
        type="PROCESS_INBOUND_MESSAGE",
        payload={"mensagem_id": mensagem_id, "contato_telefone": CONTATO},
        attempts=1,
        max_attempts=3,
    )
    monkeypatch.setattr(processamento, "concluir_job", lambda session, job: None)

    with pytest.raises(ColisaoIdSaida):
        processar_mensagem(
            None,
            job,
            cliente_llm=ClienteFalso(),
            session_factory=sessionmaker(bind=engine_admin),
        )

    assert _saidas(tenant_a) == []
    assert _auditoria(tenant_a) == []


def test_a_saida_e_gravada_pela_conta_app_clinicas(tenant, monkeypatch):
    contas = []
    gravar_original = processamento.gravar_saida

    def gravar_espiao(session, *args, **kwargs):
        contas.append(session.execute(text("SELECT current_user")).scalar())
        return gravar_original(session, *args, **kwargs)

    monkeypatch.setattr(processamento, "gravar_saida", gravar_espiao)
    _processar_e_auditar(tenant, URGENTE, ClienteFalso())

    assert contas == ["app_clinicas", "app_clinicas"]
    assert len(_saidas(tenant)) == 2


def test_log_da_urgencia_nao_tem_texto_nem_telefone(tenant):
    _criar_conversa(tenant, human_mode=True)

    with capture_logs() as logs:
        _processar_e_auditar(tenant, URGENTE, ClienteFalso())

    assert URGENTE not in repr(logs)
    assert CONTATO not in repr(logs)
    assert MENSAGEM_URGENCIA not in repr(logs)


def test_saida_fica_so_no_tenant_do_job_vista_pela_app_clinicas(dois_tenants):
    tenant_a, tenant_b = dois_tenants

    _processar_e_auditar(tenant_a, URGENTE, ClienteFalso())

    assert _contar_saidas_como_app_clinicas(tenant_a) == 2
    assert _contar_saidas_como_app_clinicas(tenant_b) == 0


def test_sem_rls_a_saida_usa_o_tenant_e_o_contato_do_job(dois_tenants, monkeypatch):
    """Verifica o codigo, nao o RLS (regra 19). O job e ficticio, entao a conclusao
    e trocada por nada."""
    tenant_a, tenant_b = dois_tenants
    mensagem_id = _gravar_mensagem(tenant_a, CONTATO, URGENTE)
    job = JobCapturado(
        id=0,
        tenant_id=tenant_a,
        type="PROCESS_INBOUND_MESSAGE",
        payload={"mensagem_id": mensagem_id, "contato_telefone": CONTATO},
        attempts=1,
        max_attempts=3,
    )
    monkeypatch.setattr(processamento, "concluir_job", lambda session, job: None)

    processar_mensagem(
        None,
        job,
        cliente_llm=ClienteFalso(),
        session_factory=sessionmaker(bind=engine_admin),
    )

    assert [(s.contato_telefone, s.conteudo) for s in _saidas(tenant_a)] == [
        (CONTATO, MENSAGEM_URGENCIA), (CONTATO, MENSAGEM_OFERTA_AVISO_URGENCIA)
    ]
    assert _saidas(tenant_b) == []


def _conversas_com_human_mode_cruzado(tenant_a, tenant_b, ligado_em):
    """Mesmo contato nas duas clinicas, com human_mode so em uma. A conversa da B
    e criada primeiro, para uma leitura sem filtro de tenant tender a encontra-la."""
    _criar_conversa(tenant_b, human_mode=ligado_em == "b")
    _criar_conversa(tenant_a, human_mode=ligado_em == "a")


@pytest.mark.parametrize("ligado_em", ["a", "b"])
def test_human_mode_vale_so_na_clinica_da_conversa(dois_tenants, ligado_em):
    tenant_a, tenant_b = dois_tenants
    _conversas_com_human_mode_cruzado(tenant_a, tenant_b, ligado_em)
    cliente = ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9)))

    _processar_e_auditar(tenant_a, ADMINISTRATIVA, cliente)

    assert len(cliente.chamadas) == (0 if ligado_em == "a" else 2)
    assert _conversa(tenant_a) == (
        IDLE if ligado_em == "a" else AGUARDANDO_CONFIRMACAO, ligado_em == "a",
    )
    assert _conversa(tenant_b) == (IDLE, ligado_em == "b")


@pytest.mark.parametrize("ligado_em", ["a", "b"])
def test_sem_rls_o_human_mode_vem_da_conversa_do_tenant_do_job(
    dois_tenants, monkeypatch, ligado_em
):
    """Verifica o filtro de tenant de conversa_travada, nao o RLS (regra 19).

    Limitacao: sem o filtro, o SELECT devolve a conversa que o Postgres encontrar
    primeiro, sem ordem garantida. A mutacao so e pega quando vem a da clinica B,
    criada antes. Tornar o teste deterministico exigiria mudar conversa_travada. Os
    testes pela app_clinicas nao dependem da ordem.
    """
    tenant_a, tenant_b = dois_tenants
    _conversas_com_human_mode_cruzado(tenant_a, tenant_b, ligado_em)
    mensagem_id = _gravar_mensagem(tenant_a, CONTATO, ADMINISTRATIVA)
    job = JobCapturado(
        id=0,
        tenant_id=tenant_a,
        type="PROCESS_INBOUND_MESSAGE",
        payload={"mensagem_id": mensagem_id, "contato_telefone": CONTATO},
        attempts=1,
        max_attempts=3,
    )
    monkeypatch.setattr(processamento, "concluir_job", lambda session, job: None)
    cliente = ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9)))

    processar_mensagem(
        None,
        job,
        cliente_llm=cliente,
        session_factory=sessionmaker(bind=engine_admin),
    )

    assert len(cliente.chamadas) == (0 if ligado_em == "a" else 2)


@pytest.mark.parametrize(
    "id_ja_gravado", [False, True], ids=["id_novo", "id_ja_gravado"]
)
def test_policy_recusa_gravar_saida_com_tenant_diferente_da_sessao(
    dois_tenants, id_ja_gravado
):
    """Com o id ja gravado na B, a policy recusa antes de o ON CONFLICT DO NOTHING
    encontrar o conflito. Sem isso, o INSERT nao daria erro e a recusa dependeria
    so da conferencia de gravar_saida."""
    tenant_a, tenant_b = dois_tenants
    mensagem_id = _gravar_mensagem(tenant_b, CONTATO, URGENTE)
    saida_id = id_saida(tenant_b, mensagem_id, TIPO_URGENCIA)
    if id_ja_gravado:
        _ocupar_id(tenant_b, saida_id, CONTATO, MENSAGEM_URGENCIA, "saida")
    session = SessionLocal()
    try:
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_a}
        )
        with pytest.raises(DBAPIError) as erro:
            gravar_saida(
                session,
                tenant_b,
                CONTATO,
                mensagem_id,
                TIPO_URGENCIA,
                MENSAGEM_URGENCIA,
            )
        # 42501: recusado pelo WITH CHECK da policy isolamento_tenant
        assert erro.value.orig.pgcode == "42501"
    finally:
        session.rollback()
        session.close()

    assert _saidas(tenant_a) == []
    assert [s.id for s in _saidas(tenant_b)] == ([saida_id] if id_ja_gravado else [])
