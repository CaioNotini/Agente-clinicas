"""Restricoes de schema dos dados administrativos da clinica (tarefa 8.5, ADR 0014).

As escritas passam pela app_clinicas com o tenant da sessao, o mesmo caminho da
aplicacao: assim a EXCLUDE, os CHECKs e a UNIQUE sao exercitados sob o RLS. A conta
de administracao (cnotini) so cria e apaga as clinicas.
"""
import uuid
from contextlib import contextmanager
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL

engine_app = create_engine(DATABASE_URL)
engine_admin = create_engine(MIGRATION_DATABASE_URL)

EXCLUSAO = "23P01"
CHECK = "23514"
UNICA = "23505"


@pytest.fixture
def clinicas():
    """Duas clinicas vazias. Tudo que elas tiverem e apagado no fim."""
    tenants = (str(uuid.uuid4()), str(uuid.uuid4()))
    with engine_admin.begin() as conexao:
        for tenant in tenants:
            conexao.execute(
                text("INSERT INTO clinicas (tenant_id, nome, ativo) VALUES (:t, 'Clinica 8.5', true)"),
                {"t": tenant},
            )
    yield tenants
    with engine_admin.begin() as conexao:
        for tabela in ("horarios_funcionamento", "convenios", "servicos", "clinicas"):
            conexao.execute(
                text(f"DELETE FROM {tabela} WHERE tenant_id IN (:a, :b)"),
                {"a": tenants[0], "b": tenants[1]},
            )


@contextmanager
def _sessao(tenant):
    """Transacao da app_clinicas com app.tenant_id definido, confirmada no fim."""
    with engine_app.begin() as conexao:
        conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant})
        yield conexao


def _faixa(tenant, dia, inicio, fim, ativo=True):
    with _sessao(tenant) as conexao:
        conexao.execute(
            text(
                "INSERT INTO horarios_funcionamento (tenant_id, dia_semana, hora_inicio, hora_fim, ativo) "
                "VALUES (:t, :d, :i, :f, :a)"
            ),
            {"t": tenant, "d": dia, "i": inicio, "f": fim, "a": ativo},
        )


def _recusa(codigo, funcao, *args, **kwargs):
    """A escrita falha com o codigo esperado, e nao com outro erro qualquer."""
    with pytest.raises(IntegrityError) as erro:
        funcao(*args, **kwargs)
    assert erro.value.orig.pgcode == codigo, erro.value.orig


def _faixas(tenant):
    with _sessao(tenant) as conexao:
        return conexao.execute(
            text(
                "SELECT dia_semana, hora_inicio::text, hora_fim::text, ativo "
                "FROM horarios_funcionamento ORDER BY dia_semana, hora_inicio"
            )
        ).fetchall()


# --- horarios_funcionamento ---------------------------------------------------


@pytest.mark.parametrize("dia", [-1, 7])
def test_dia_fora_de_0_a_6_e_recusado(clinicas, dia):
    _recusa(CHECK, _faixa, clinicas[0], dia, "08:00", "12:00")


@pytest.mark.parametrize("dia", [0, 6])
def test_dias_dos_extremos_sao_aceitos(clinicas, dia):
    _faixa(clinicas[0], dia, "08:00", "12:00")
    assert len(_faixas(clinicas[0])) == 1


@pytest.mark.parametrize("fim", ["07:00", "08:00"])
def test_fim_antes_ou_igual_ao_inicio_e_recusado(clinicas, fim):
    _recusa(CHECK, _faixa, clinicas[0], 1, "08:00", fim)


def test_duas_faixas_com_almoco_no_mesmo_dia_sao_aceitas(clinicas):
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _faixa(clinicas[0], 1, "13:00", "18:00")
    assert len(_faixas(clinicas[0])) == 2


def test_faixas_encostadas_sao_aceitas(clinicas):
    """Intervalo semiaberto: 12h de uma faixa e o inicio da seguinte."""
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _faixa(clinicas[0], 1, "12:00", "18:00")
    assert len(_faixas(clinicas[0])) == 2


@pytest.mark.parametrize(
    "inicio, fim",
    [("11:00", "14:00"), ("09:00", "10:00"), ("07:00", "19:00"), ("08:00", "12:00")],
)
def test_faixa_ativa_sobreposta_e_recusada(clinicas, inicio, fim):
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _recusa(EXCLUSAO, _faixa, clinicas[0], 1, inicio, fim)
    assert len(_faixas(clinicas[0])) == 1


def test_mesma_faixa_em_outro_dia_e_aceita(clinicas):
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _faixa(clinicas[0], 2, "08:00", "12:00")
    assert len(_faixas(clinicas[0])) == 2


def test_faixa_inativa_nao_conflita(clinicas):
    _faixa(clinicas[0], 1, "08:00", "12:00", ativo=False)
    _faixa(clinicas[0], 1, "09:00", "11:00")
    assert len(_faixas(clinicas[0])) == 2


def test_reativar_faixa_sobreposta_e_recusado(clinicas):
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _faixa(clinicas[0], 1, "09:00", "11:00", ativo=False)

    def reativar():
        with _sessao(clinicas[0]) as conexao:
            conexao.execute(text("UPDATE horarios_funcionamento SET ativo = true WHERE NOT ativo"))

    _recusa(EXCLUSAO, reativar)


def test_mesma_faixa_em_outra_clinica_e_aceita(clinicas):
    """A EXCLUDE compara so faixas da mesma clinica."""
    _faixa(clinicas[0], 1, "08:00", "12:00")
    _faixa(clinicas[1], 1, "08:00", "12:00")
    assert len(_faixas(clinicas[0])) == 1
    assert len(_faixas(clinicas[1])) == 1


def test_faixa_nova_nasce_ativa(clinicas):
    with _sessao(clinicas[0]) as conexao:
        conexao.execute(
            text(
                "INSERT INTO horarios_funcionamento (tenant_id, dia_semana, hora_inicio, hora_fim) "
                "VALUES (:t, 1, '08:00', '12:00')"
            ),
            {"t": clinicas[0]},
        )
    assert _faixas(clinicas[0]) == [(1, "08:00:00", "12:00:00", True)]


# --- convenios ----------------------------------------------------------------


def _convenio(tenant, nome):
    with _sessao(tenant) as conexao:
        conexao.execute(
            text("INSERT INTO convenios (tenant_id, nome) VALUES (:t, :n)"),
            {"t": tenant, "n": nome},
        )


def test_convenio_repetido_na_mesma_clinica_e_recusado(clinicas):
    _convenio(clinicas[0], "Unimed")
    _recusa(UNICA, _convenio, clinicas[0], "Unimed")


def test_mesmo_convenio_em_outra_clinica_e_aceito(clinicas):
    _convenio(clinicas[0], "Unimed")
    _convenio(clinicas[1], "Unimed")


def test_convenio_novo_nasce_ativo(clinicas):
    _convenio(clinicas[0], "Unimed")
    with _sessao(clinicas[0]) as conexao:
        assert conexao.execute(text("SELECT ativo FROM convenios")).scalar() is True


# --- servicos.preco e tipo_preco ----------------------------------------------


def _servico(tenant, preco, tipo):
    with _sessao(tenant) as conexao:
        return conexao.execute(
            text(
                "INSERT INTO servicos (tenant_id, nome, preco, tipo_preco) "
                "VALUES (:t, 'Consulta', :p, :tp) RETURNING preco"
            ),
            {"t": tenant, "p": preco, "tp": tipo},
        ).scalar()


def test_preco_volta_como_decimal_com_duas_casas(clinicas):
    assert _servico(clinicas[0], Decimal("250.00"), "fixo") == Decimal("250.00")


def test_preco_com_mais_casas_e_arredondado(clinicas):
    assert _servico(clinicas[0], Decimal("249.995"), "fixo") == Decimal("250.00")


@pytest.mark.parametrize(
    "preco, tipo",
    [
        (Decimal("250.00"), "fixo"),
        (Decimal("180.00"), "a_partir_de"),
        (None, "sob_avaliacao"),
        (None, None),
        (Decimal("0.00"), "fixo"),
    ],
)
def test_combinacoes_validas_de_preco(clinicas, preco, tipo):
    assert _servico(clinicas[0], preco, tipo) == preco


@pytest.mark.parametrize(
    "preco, tipo",
    [
        (None, "fixo"),
        (None, "a_partir_de"),
        (Decimal("100.00"), "sob_avaliacao"),
        (Decimal("100.00"), None),
        (Decimal("100.00"), "gratis"),
        (None, "gratis"),
        (Decimal("-1.00"), "fixo"),
    ],
)
def test_combinacoes_invalidas_de_preco_sao_recusadas(clinicas, preco, tipo):
    _recusa(CHECK, _servico, clinicas[0], preco, tipo)


# --- clinicas.endereco --------------------------------------------------------


def test_endereco_e_gravado_e_lido_pela_propria_clinica(clinicas):
    endereco = "Rua Ficticia, 100, Centro"
    with _sessao(clinicas[0]) as conexao:
        conexao.execute(
            text("UPDATE clinicas SET endereco = :e WHERE tenant_id = :t"),
            {"e": endereco, "t": clinicas[0]},
        )
    with _sessao(clinicas[0]) as conexao:
        assert conexao.execute(text("SELECT endereco FROM clinicas")).scalar() == endereco


def test_endereco_e_opcional(clinicas):
    with _sessao(clinicas[1]) as conexao:
        assert conexao.execute(text("SELECT endereco FROM clinicas")).scalar() is None
