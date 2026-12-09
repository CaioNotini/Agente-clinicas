"""O bloco da clinica so traz o conteudo permitido e ativo da propria clinica (tarefa 8.7).

Criterios de pronto da etapa 8: o bloco nunca traz texto de outro tenant, verificado
pela app_clinicas, e o texto bloqueado nunca entra, verificado com um marcador, sem
chamar a API. As duas clinicas recebem a carga ficticia completa e marcadores
proprios. A conta de administracao so cria e apaga as clinicas (regra 19).
"""
import uuid
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, NoResultFound

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL
from app.conhecimento.bloco import LIMITE_TOKENS_TEXTO, ler_texto_permitido, montar_bloco
from app.conhecimento.ficha import ler_ficha
from scripts import carregar_clinica_ficticia as carga

engine_app = create_engine(DATABASE_URL)
engine_admin = create_engine(MIGRATION_DATABASE_URL)

TABELAS = (
    "campos_cadastro", "conhecimento_clinica", "servicos", "profissionais", "convenios",
    "horarios_funcionamento", "regras_agendamento", "clinicas",
)


# Faixa ativa de domingo exclusiva de cada clinica, e a linha esperada na ficha
DOMINGO = {"A": {"i": "07:00", "f": "07:30"}, "B": {"i": "06:00", "f": "06:30"}}
LINHA_DOMINGO = {s: f"- domingo: das {d['i']} às {d['f']}" for s, d in DOMINGO.items()}


@contextmanager
def _sessao(tenant):
    with engine_app.begin() as conexao:
        conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
        yield conexao


def _marcas(tenant, sufixo):
    """Um item ativo e um inativo de cada tipo, com marcadores so desta clinica."""
    with _sessao(tenant) as conexao:
        t = {"t": str(tenant)}
        conexao.execute(
            text("UPDATE clinicas SET endereco = :e WHERE tenant_id = :t"),
            {**t, "e": f"Rua Exclusiva {sufixo}, 1"},
        )
        conexao.execute(
            text(
                "INSERT INTO conhecimento_clinica (tenant_id, titulo, conteudo, categoria, ativo) VALUES "
                "(:t, :t1, :c1, 'permitido', true), (:t, :t2, :c2, 'permitido', false)"
            ),
            {**t, "t1": f"Texto {sufixo}", "c1": f"TEXTO-ATIVO-{sufixo}",
             "t2": f"Inativo {sufixo}", "c2": f"TEXTO-INATIVO-{sufixo}"},
        )
        conexao.execute(
            text(
                "INSERT INTO convenios (tenant_id, nome, ativo) VALUES "
                "(:t, :n1, true), (:t, :n2, false)"
            ),
            {**t, "n1": f"Convenio Exclusivo {sufixo}", "n2": f"Convenio Inativo {sufixo}"},
        )
        conexao.execute(
            text(
                "INSERT INTO profissionais (tenant_id, nome, ativo) VALUES "
                "(:t, :n1, true), (:t, :n2, false)"
            ),
            {**t, "n1": f"Profissional Exclusivo {sufixo}", "n2": f"Profissional Inativo {sufixo}"},
        )
        conexao.execute(
            text("INSERT INTO servicos (tenant_id, nome, ativo) VALUES (:t, :n1, true), (:t, :n2, false)"),
            {**t, "n1": f"Servico Exclusivo {sufixo}", "n2": f"Servico Inativo {sufixo}"},
        )
        # Domingo, que a carga deixa fechado: uma faixa ativa so desta clinica e uma
        # inativa igual nas duas
        conexao.execute(
            text(
                "INSERT INTO horarios_funcionamento (tenant_id, dia_semana, hora_inicio, hora_fim, ativo) "
                "VALUES (:t, 6, :i, :f, true), (:t, 6, '09:00', '10:00', false)"
            ),
            {**t, **DOMINGO[sufixo]},
        )


@pytest.fixture(scope="module")
def clinicas():
    tenants = (uuid.uuid4(), uuid.uuid4())
    for tenant, sufixo in zip(tenants, ("A", "B")):
        with engine_admin.begin() as conexao:
            carga.criar_clinica(conexao, tenant)
        with engine_app.begin() as conexao:
            carga.carregar_dados(conexao, tenant)
        _marcas(tenant, sufixo)
    yield tenants
    with engine_admin.begin() as conexao:
        for tabela in TABELAS:
            conexao.execute(
                text(f"DELETE FROM {tabela} WHERE tenant_id IN (:a, :b)"),
                {"a": str(tenants[0]), "b": str(tenants[1])},
            )


def _bloco(tenant):
    with _sessao(tenant) as conexao:
        return montar_bloco(conexao)


@pytest.mark.parametrize("propria, outra", [("A", "B"), ("B", "A")])
def test_bloco_traz_so_a_propria_clinica(clinicas, propria, outra):
    tenant = clinicas[0] if propria == "A" else clinicas[1]
    texto = _bloco(tenant).texto
    # Controle: sem os proprios marcadores, a ausencia dos da outra nao provaria nada
    for proprio in _exclusivos(propria):
        assert proprio in texto
    for alheio in _exclusivos(outra):
        assert alheio not in texto
    # A carga e igual nas duas clinicas, entao um vazamento dela nao mudaria o texto,
    # so somaria itens. As contagens exatas pegam essa soma.
    with _sessao(tenant) as conexao:
        dados = ler_ficha(conexao)
        entradas = ler_texto_permitido(conexao)
    assert (
        len(dados.horarios), len(dados.convenios), len(dados.profissionais),
        len(dados.servicos), len(entradas),
    ) == (
        len(carga.HORARIOS) + 1, len(carga.CONVENIOS) + 1, len(carga.PROFISSIONAIS) + 1,
        len(carga.SERVICOS) + 1, len(carga.TEXTO_PERMITIDO) + 1,
    )


def _exclusivos(sufixo):
    """Um item de cada fonte do bloco, que so a clinica do sufixo tem."""
    return (
        f"TEXTO-ATIVO-{sufixo}",
        f"Rua Exclusiva {sufixo}",
        f"Convenio Exclusivo {sufixo}",
        f"Profissional Exclusivo {sufixo}",
        f"Servico Exclusivo {sufixo}",
        LINHA_DOMINGO[sufixo],
    )


def test_texto_bloqueado_nunca_entra(clinicas):
    with _sessao(clinicas[0]) as conexao:
        # Controle: o texto bloqueado existe e a sessao o enxerga
        bloqueados = conexao.execute(
            text("SELECT conteudo FROM conhecimento_clinica WHERE categoria = 'bloqueado'")
        ).scalars().all()
        texto = montar_bloco(conexao).texto
    assert any(carga.MARCADOR_BLOQUEADO in conteudo for conteudo in bloqueados)
    assert carga.MARCADOR_BLOQUEADO not in texto
    assert carga.TEXTO_BLOQUEADO[0] not in texto


@pytest.mark.parametrize(
    "inativo",
    ["TEXTO-INATIVO-A", "Convenio Inativo A", "Profissional Inativo A", "Servico Inativo A"],
)
def test_item_inativo_nao_entra(clinicas, inativo):
    assert inativo not in _bloco(clinicas[0]).texto


def test_faixa_inativa_nao_entra_no_horario(clinicas):
    """O domingo mostra so a faixa ativa, sem a inativa das 09:00."""
    assert LINHA_DOMINGO["A"] in _bloco(clinicas[0]).texto.splitlines()


def test_texto_permitido_da_carga_entra_inteiro(clinicas):
    texto = _bloco(clinicas[0]).texto
    for titulo, conteudo in carga.TEXTO_PERMITIDO:
        assert f"{titulo}:\n{conteudo}" in texto


def test_sem_tenant_na_sessao_nao_monta_bloco(clinicas):
    with pytest.raises(DBAPIError):
        with engine_app.begin() as conexao:
            montar_bloco(conexao)


def test_tenant_sem_clinica_nao_monta_bloco(clinicas):
    """Tenant valido sem clinica nao ganha ficha vazia nem a de outra clinica."""
    with pytest.raises(NoResultFound):
        _bloco(uuid.uuid4())


def test_texto_permitido_da_clinica_ficticia_fica_abaixo_do_limite(clinicas):
    """Criterio de pronto da etapa 8: tamanho medido e abaixo do gatilho do ADR 0015."""
    bloco = _bloco(clinicas[0])
    assert 0 < bloco.tokens_estimados_texto_livre < LIMITE_TOKENS_TEXTO
