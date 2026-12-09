"""Resposta administrativa com a API real da Anthropic (tarefa 8.8, regra 22).

Marcador llm_real: fora da CI e fora do pytest padrao. So o desenvolvedor roda, com
`pytest -m llm_real tests/llm_real/test_resposta_real.py -v`, depois de aprovar a
execucao. A implementacao foi aprovada em 2026-12-02.

O que so a chamada real prova: que o bloco da clinica fica acima do minimo do prompt
caching e e lido do cache na chamada seguinte, e que o modelo segue o esquema e a
regra de nao inventar num caso com e num caso sem informacao. A qualidade das
respostas em geral e medida pela avaliacao da tarefa 8.9.

Usa o banco local: a clinica ficticia e carregada num tenant aleatorio e apagada no
fim. 3 chamadas pagas no LLM_MODEL, em ordem, na mesma clinica. Pior caso com o
claude-haiku-5-5 e o max_tokens padrao: menos de US$ 0,01.
"""
import os
import uuid

import pytest
from sqlalchemy import create_engine, text

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL
from app.conhecimento.resposta import (
    MOTIVO_SEM_INFORMACAO,
    ORIGEM_LLM,
    ORIGEM_SEM_INFORMACAO,
    responder_duvida,
)
from app.llm.fabrica import criar_cliente_llm
from scripts import carregar_clinica_ficticia as carga

_FALTANDO = [nome for nome in ("ANTHROPIC_API_KEY", "LLM_MODEL") if not os.getenv(nome)]
pytestmark = [
    pytest.mark.llm_real,
    pytest.mark.skipif(
        bool(_FALTANDO),
        reason=f"variaveis ausentes para o teste real: {', '.join(_FALTANDO)}",
    ),
]

TIMEOUT_REAL = 60

engine_app = create_engine(DATABASE_URL)
engine_admin = create_engine(MIGRATION_DATABASE_URL)

TABELAS = (
    "campos_cadastro", "conhecimento_clinica", "servicos", "profissionais", "convenios",
    "horarios_funcionamento", "regras_agendamento", "clinicas",
)


@pytest.fixture(scope="module")
def clinica():
    tenant = uuid.uuid4()
    with engine_admin.begin() as conexao:
        carga.criar_clinica(conexao, tenant)
    with engine_app.begin() as conexao:
        carga.carregar_dados(conexao, tenant)
    yield str(tenant)
    with engine_admin.begin() as conexao:
        for tabela in TABELAS:
            conexao.execute(text(f"DELETE FROM {tabela} WHERE tenant_id = :t"), {"t": str(tenant)})


@pytest.fixture(scope="module")
def cliente():
    return criar_cliente_llm()


def _responder(clinica, cliente, pergunta):
    with engine_app.begin() as conexao:
        conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": clinica})
        resultado = responder_duvida(conexao, pergunta, cliente_llm=cliente, tenant_id=clinica)
    uso = resultado.resposta_llm
    print(
        f"\n{pergunta!r}: origem={resultado.origem} motivo={resultado.motivo} "
        f"entrada={uso.tokens_entrada} cache_escrita={uso.tokens_cache_escrita} "
        f"cache_leitura={uso.tokens_cache_leitura} saida={uso.tokens_saida}"
    )
    return resultado


# Os testes rodam na ordem do arquivo: o primeiro grava o cache, o segundo o le.


@pytest.mark.timeout(TIMEOUT_REAL)
def test_1_pergunta_da_ficha_e_respondida_e_o_bloco_entra_no_cache(clinica, cliente):
    resultado = _responder(clinica, cliente, "Quanto custa a consulta particular?")
    assert resultado.origem == ORIGEM_LLM, resultado
    assert "250" in resultado.texto
    uso = resultado.resposta_llm
    # Gravado agora ou ja no cache de uma execucao recente: nos dois casos o bloco
    # passou do minimo do prompt caching
    assert uso.tokens_cache_escrita + uso.tokens_cache_leitura > 0


@pytest.mark.timeout(TIMEOUT_REAL)
def test_2_segunda_pergunta_le_o_bloco_do_cache(clinica, cliente):
    resultado = _responder(clinica, cliente, "Qual o endereço da clínica?")
    assert resultado.origem == ORIGEM_LLM, resultado
    assert "Rua Fictícia, 100" in resultado.texto
    assert resultado.resposta_llm.tokens_cache_leitura > 0


@pytest.mark.timeout(TIMEOUT_REAL)
def test_3_pergunta_sem_informacao_nao_inventa(clinica, cliente):
    resultado = _responder(clinica, cliente, "Vocês têm estacionamento?")
    assert (resultado.origem, resultado.motivo) == (ORIGEM_SEM_INFORMACAO, MOTIVO_SEM_INFORMACAO)
