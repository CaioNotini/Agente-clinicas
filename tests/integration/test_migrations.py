"""Migrations rodadas num banco temporario do mesmo cluster.

Cada teste cria um banco vazio, roda o Alembic nele em subprocesso (DB_NAME
trocado no ambiente) e apaga o banco no fim. O banco dos outros testes nao e
tocado. Roles valem para o cluster inteiro, entao as roles criadas pelo banco
principal ja existem quando as migrations rodam no banco temporario.

Limite: descer abaixo da c77398abee4a no banco temporario falharia, porque o
downgrade apaga worker_jobs e ela tem grants no banco principal. Por isso estes
testes nao descem ate a base. O ciclo completo roda na CI, num banco unico.

Usa a conta de migrations (cnotini) para criar e apagar o banco, como o Alembic.
"""
import os
import subprocess
import sys
import uuid
from importlib import import_module
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL
from scripts import carregar_clinica_ficticia as carga

RAIZ = Path(__file__).resolve().parents[2]

engine_admin = create_engine(MIGRATION_DATABASE_URL, isolation_level="AUTOCOMMIT")


@pytest.fixture
def banco_temporario():
    nome = f"agente_migr_{uuid.uuid4().hex[:8]}"
    with engine_admin.connect() as conexao:
        conexao.execute(text(f'CREATE DATABASE "{nome}"'))
    try:
        yield nome
    finally:
        with engine_admin.connect() as conexao:
            conexao.execute(text(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)'))


def _alembic(banco, *argumentos):
    return subprocess.run(
        [sys.executable, "-m", "alembic", *argumentos],
        cwd=RAIZ,
        env={**os.environ, "DB_NAME": banco},
        capture_output=True,
        text=True,
        timeout=180,
    )


def _head():
    """Head unico da cadeia de migrations, lido do proprio Alembic."""
    return ScriptDirectory.from_config(Config(str(RAIZ / "alembic.ini"))).get_current_head()


def _consultar(banco, sql, parametros=None):
    url = make_url(MIGRATION_DATABASE_URL).set(database=banco)
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.connect() as conexao:
            return conexao.execute(text(sql), parametros or {}).fetchall()
    finally:
        engine.dispose()


@pytest.mark.timeout(240)
def test_upgrade_head_num_segundo_banco_do_mesmo_cluster(banco_temporario):
    """B3: com as roles ja criadas por outro banco, o upgrade nao falha no CREATE ROLE."""
    resultado = _alembic(banco_temporario, "upgrade", "head")

    assert resultado.returncode == 0, resultado.stderr[-2000:]
    versao = _consultar(banco_temporario, "SELECT version_num FROM alembic_version")
    assert versao == [(_head(),)]
    # A troca de scheduler_service por worker_jobs continua valendo no cluster
    roles = _consultar(
        banco_temporario,
        "SELECT rolname FROM pg_roles WHERE rolname IN ('scheduler_service', 'worker_jobs')",
    )
    assert roles == [("worker_jobs",)]


def _constraints_de_mensagens(banco):
    return _consultar(
        banco,
        "SELECT conname, contype FROM pg_constraint "
        "WHERE conrelid = 'mensagens'::regclass AND contype IN ('p', 'u') "
        "ORDER BY conname",
    )


HEAD_MENSAGENS = [("mensagens_pkey", "p"), ("uq_mensagens_tenant_id_id", "u")]


@pytest.mark.timeout(240)
def test_downgrade_de_mensagens_volta_ao_estado_original(banco_temporario):
    """A6: cada downgrade devolve mensagens.id ao estado que a migration encontrou.

    Estados esperados: depois da c77398abee4a, uma PK chamada pk_mensagens (nome
    dado pela d109eb356688). Depois da 1bc74598f301, nenhuma PK, porque ela
    removeu a unica. Depois da 7e9ab495716d, a PK mensagens_pkey. No head, a
    c3d8e5a1f297 (tarefa 5.4) soma a UNIQUE (tenant_id, id), alvo da FK composta de
    handoffs.mensagem_id.
    """
    resultado = _alembic(banco_temporario, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _constraints_de_mensagens(banco_temporario) == HEAD_MENSAGENS

    # Desfaz a 7e9ab495716d: volta ao estado sem PK deixado pela 1bc74598f301
    resultado = _alembic(banco_temporario, "downgrade", "9d01c00e9d65")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _constraints_de_mensagens(banco_temporario) == []

    # Desfaz a 1bc74598f301: volta a PK pk_mensagens, sem UNIQUE extra
    resultado = _alembic(banco_temporario, "downgrade", "c77398abee4a")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _constraints_de_mensagens(banco_temporario) == [("pk_mensagens", "p")]

    resultado = _alembic(banco_temporario, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _constraints_de_mensagens(banco_temporario) == HEAD_MENSAGENS


def _executar(banco, sql, parametros=None):
    url = make_url(MIGRATION_DATABASE_URL).set(database=banco)
    engine = create_engine(url, poolclass=NullPool)
    try:
        with engine.begin() as conexao:
            conexao.execute(text(sql), parametros or {})
    finally:
        engine.dispose()


def _semear_handoff_anterior(banco, motivo):
    tenant = str(uuid.uuid4())
    _executar(banco, "INSERT INTO clinicas (tenant_id, nome) VALUES (:t, 'Clínica Fictícia')", {"t": tenant})
    _executar(
        banco,
        "INSERT INTO conversas (tenant_id, contato_telefone) VALUES (:t, '(00) 90000-0950')",
        {"t": tenant},
    )
    _executar(
        banco,
        "INSERT INTO handoffs (tenant_id, conversa_id, motivo) "
        "SELECT tenant_id, id, :motivo FROM conversas WHERE tenant_id = :t",
        {"t": tenant, "motivo": motivo},
    )
    return tenant


@pytest.mark.timeout(240)
def test_acao_pendente_normaliza_todos_os_tenants_e_downgrade_limpa_pendencias(banco_temporario):
    banco = banco_temporario
    anterior = "1df69e4c82ab"
    assert _alembic(banco, "upgrade", anterior).returncode == 0
    for _ in range(2):
        _semear_handoff_anterior(banco, "cancelamento_fora_da_janela")
    _semear_handoff_anterior(banco, "configuracao_invalida")

    resultado = _alembic(banco, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr
    consulta_motivos = "SELECT motivo, count(*) FROM handoffs GROUP BY motivo ORDER BY motivo"
    motivos = [("cancelamento_fora_janela", 2), ("configuracao_invalida", 1)]
    assert _consultar(banco, consulta_motivos) == motivos
    _executar(
        banco,
        "UPDATE conversas SET estado_conversa = 'aguardando_confirmacao', "
        "oferta_handoff_motivo = 'urgencia', oferta_handoff_em = now(), "
        "coleta_paciente_nome = 'Paciente Fictício'",
    )

    resultado = _alembic(banco, "downgrade", anterior)
    assert resultado.returncode == 0, resultado.stderr
    assert _consultar(banco, "SELECT estado_conversa FROM conversas") == [("idle",)] * 3
    assert _consultar(banco, consulta_motivos) == motivos
    assert not _consultar(
        banco,
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'conversas' AND column_name IN "
        "('acao_tipo', 'oferta_handoff_motivo', 'coleta_paciente_nome')",
    )


@pytest.mark.timeout(240)
def test_acao_pendente_aborta_sem_normalizar_se_houver_motivo_desconhecido(banco_temporario):
    banco = banco_temporario
    anterior = "1df69e4c82ab"
    assert _alembic(banco, "upgrade", anterior).returncode == 0
    _semear_handoff_anterior(banco, "cancelamento_fora_da_janela")
    _semear_handoff_anterior(banco, "motivo_sem_equivalencia")

    resultado = _alembic(banco, "upgrade", "head")

    assert resultado.returncode != 0
    assert "handoffs com motivo sem equivalência: 1" in resultado.stderr
    assert _consultar(banco, "SELECT version_num FROM alembic_version") == [(anterior,)]
    assert _consultar(banco, "SELECT motivo FROM handoffs ORDER BY motivo") == [
        ("cancelamento_fora_da_janela",), ("motivo_sem_equivalencia",),
    ]


def test_acao_pendente_migration_rejeita_role_sujeita_ao_rls():
    migracao = import_module("migrations.versions.37b6af09d105_acao_pendente_conversa")
    engine = create_engine(MIGRATION_DATABASE_URL, poolclass=NullPool)
    try:
        with engine.begin() as conexao:
            conexao.execute(text("SET LOCAL ROLE app_clinicas"))
            with Operations.context(MigrationContext.configure(conexao)):
                with pytest.raises(RuntimeError, match="não enxerga todas as linhas de handoffs"):
                    migracao.upgrade()
    finally:
        engine.dispose()


@pytest.mark.timeout(240)
def test_cadastro_upgrade_e_downgrade_com_p1_carregada(banco_temporario):
    banco = banco_temporario
    anterior = "f6c2d8a4b917"
    assert _alembic(banco, "upgrade", "head").returncode == 0
    tenant = carga.TENANT_FICTICIO
    for url, carregar in ((MIGRATION_DATABASE_URL, carga.criar_clinica), (DATABASE_URL, carga.carregar_dados)):
        engine = create_engine(make_url(url).set(database=banco), poolclass=NullPool)
        with engine.begin() as conexao:
            carregar(conexao, tenant)

    def dados_p1():
        return _consultar(banco, "SELECT c.nome, p.nome FROM clinicas c JOIN profissionais p USING (tenant_id) WHERE c.tenant_id = :t ORDER BY p.nome", {"t": tenant})

    antes = dados_p1()
    assert len(antes) == len(carga.PROFISSIONAIS)
    for direcao, revisao in (("downgrade", anterior), ("upgrade", "head"), ("downgrade", anterior)):
        resultado = _alembic(banco, direcao, revisao)
        assert resultado.returncode == 0, resultado.stderr
        assert dados_p1() == antes
        if direcao == "upgrade":
            assert _consultar(banco, "SELECT count(*) FROM campos_cadastro") == [(0,)]
            assert _consultar(banco, "SELECT atende_menores FROM clinicas") == [(False,)]
        else:
            assert _consultar(banco, "SELECT to_regclass('campos_cadastro')") == [(None,)]
            assert not _consultar(banco, "SELECT 1 FROM information_schema.columns WHERE column_name IN ('atende_menores', 'politica_fora_antecedencia', 'telefone_handoff')")


def _precos(banco):
    return _consultar(banco, "SELECT nome, preco FROM servicos ORDER BY nome")


def _existe(banco, sql):
    return _consultar(banco, sql)[0][0]


@pytest.mark.timeout(240)
def test_dados_administrativos_convertem_preco_e_desfazem_no_downgrade(banco_temporario):
    """Tarefa 8.5: preco Float gravado antes vira Numeric(10,2) fixo, e o downgrade
    devolve Float sem as tabelas, o tipo faixa_horaria e as colunas novas."""
    resultado = _alembic(banco_temporario, "upgrade", "a5587f532a88")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    tenant = str(uuid.uuid4())
    _executar(banco_temporario, "INSERT INTO clinicas (tenant_id, nome) VALUES (:t, 'C')", {"t": tenant})
    _executar(
        banco_temporario,
        "INSERT INTO servicos (tenant_id, nome, preco) VALUES "
        "(:t, 'a_com_preco', 249.999), (:t, 'b_sem_preco', NULL)",
        {"t": tenant},
    )

    resultado = _alembic(banco_temporario, "upgrade", "e3b7a1c9d402")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _consultar(
        banco_temporario, "SELECT nome, preco::text, tipo_preco FROM servicos ORDER BY nome"
    ) == [("a_com_preco", "250.00", "fixo"), ("b_sem_preco", None, None)]

    resultado = _alembic(banco_temporario, "downgrade", "a5587f532a88")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
    assert _precos(banco_temporario) == [("a_com_preco", 250.0), ("b_sem_preco", None)]
    assert _existe(
        banco_temporario,
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name = 'servicos' AND column_name = 'preco'",
    ) == "double precision"
    assert not _existe(
        banco_temporario,
        "SELECT count(*) FROM information_schema.columns WHERE "
        "(table_name = 'servicos' AND column_name = 'tipo_preco') "
        "OR (table_name = 'clinicas' AND column_name = 'endereco')",
    )
    assert _existe(
        banco_temporario,
        "SELECT to_regclass('horarios_funcionamento') IS NULL "
        "AND to_regclass('convenios') IS NULL AND to_regtype('faixa_horaria') IS NULL",
    )
    # btree_gist fica para a EXCLUDE de agendamentos
    assert _existe(banco_temporario, "SELECT count(*) FROM pg_extension WHERE extname = 'btree_gist'") == 1

    resultado = _alembic(banco_temporario, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr[-2000:]
