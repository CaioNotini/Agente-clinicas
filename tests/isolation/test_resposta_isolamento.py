"""O LLM recebe so o bloco da clinica da sessao (tarefa 8.8).

Criterio da etapa 8: o bloco injetado pelo codigo vem da clinica da sessao, sem
texto de outra clinica nem texto bloqueado. O LLM e falso: nada vai a API. A conta
de administracao so cria e apaga as clinicas (regra 19). O resto passa pela
app_clinicas.
"""
import uuid

import pytest
from sqlalchemy import create_engine, text

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL
from app.conhecimento.resposta import responder_duvida
from scripts import carregar_clinica_ficticia as carga
from tests.llm_falso import ClienteFalso

engine_app = create_engine(DATABASE_URL)
engine_admin = create_engine(MIGRATION_DATABASE_URL)

TABELAS = (
    "campos_cadastro", "conhecimento_clinica", "servicos", "profissionais", "convenios",
    "horarios_funcionamento", "regras_agendamento", "clinicas",
)
SAIDA = '{"resposta": "ok", "tem_informacao": true, "falta_informacao": false}'


@pytest.fixture(scope="module")
def clinicas():
    tenants = (uuid.uuid4(), uuid.uuid4())
    for tenant, sufixo in zip(tenants, ("A", "B")):
        with engine_admin.begin() as conexao:
            carga.criar_clinica(conexao, tenant)
        with engine_app.begin() as conexao:
            carga.carregar_dados(conexao, tenant)
            conexao.execute(
                text(
                    "INSERT INTO conhecimento_clinica (tenant_id, titulo, conteudo, categoria) "
                    "VALUES (:t, 'Marca', :c, 'permitido')"
                ),
                {"t": str(tenant), "c": f"MARCA-RESPOSTA-{sufixo}"},
            )
    yield tenants
    with engine_admin.begin() as conexao:
        for tabela in TABELAS:
            conexao.execute(
                text(f"DELETE FROM {tabela} WHERE tenant_id IN (:a, :b)"),
                {"a": str(tenants[0]), "b": str(tenants[1])},
            )


def _contexto_enviado(tenant):
    cliente = ClienteFalso(texto=SAIDA)
    with engine_app.begin() as conexao:
        conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
        responder_duvida(conexao, "qual o endereço?", cliente_llm=cliente, tenant_id=str(tenant))
    assert len(cliente.chamadas) == 1
    return cliente.chamadas[0]["contexto_cacheado"]


@pytest.mark.parametrize("propria, outra", [(0, 1), (1, 0)])
def test_llm_recebe_so_o_bloco_da_propria_clinica(clinicas, propria, outra):
    contexto = _contexto_enviado(clinicas[propria])
    assert f"MARCA-RESPOSTA-{'AB'[propria]}" in contexto
    assert f"MARCA-RESPOSTA-{'AB'[outra]}" not in contexto
    assert carga.CLINICA["endereco"] in contexto


def test_llm_nunca_recebe_texto_bloqueado(clinicas):
    contexto = _contexto_enviado(clinicas[0])
    # Controle: o texto permitido da carga esta la
    assert carga.TEXTO_PERMITIDO[0][1] in contexto
    assert carga.MARCADOR_BLOQUEADO not in contexto
