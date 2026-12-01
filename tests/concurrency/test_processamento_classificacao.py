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

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import sessionmaker
from structlog.testing import capture_logs

from app.auditoria.registro import gravar_registro
from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_ERRO_LLM,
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
from app.core import processamento
from app.core.estados import IDLE
from app.core.processamento import MensagemNaoEncontrada, processar_mensagem
from app.db.database import SessionLocal
from app.jobs import worker
from app.jobs.worker import JobCapturado, processar_um
from app.llm.erros import ErroLLMPermanente, ErroLLMTransitorio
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
        for tabela in ("log_auditoria", "jobs", "mensagens", "conversas", "clinicas"):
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


def test_classifica_a_mensagem_do_job_e_conclui_sem_mudar_o_estado(tenant):
    job_id = _enfileirar(tenant, CONTATO, _gravar_mensagem(tenant, CONTATO, CONTEUDO))
    cliente = ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9)))

    with capture_logs() as logs:
        job = _processar(cliente)

    assert job.id == job_id
    assert _job(job_id).status == "done"
    assert _estado_conversa(tenant, CONTATO) == IDLE

    # O LLM recebeu o conteudo da mensagem do job, e so ele
    assert len(cliente.chamadas) == 1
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
