"""Smoke da etapa 7 com a API real da Anthropic (regra 22 do CLAUDE.md).

Marcador llm_real: fora da CI e fora do pytest padrao. So o desenvolvedor roda, com
`pytest -m llm_real tests/llm_real/test_etapa7_smoke.py -v`, depois de aprovar a
execucao. A implementacao foi aprovada em 2026-12-01.

O que prova, e por que so um teste real prova: o caminho completo da etapa 7 com o
modelo real. Nos outros testes o modelo e sempre o falso. O caminho e a regra, o
LLM quando a regra nao ve urgencia, os limites, a decisao e a montagem da auditoria
com o caminho e o modelo que respondeu. Os testes da 7.2 chamam classificar_por_llm
direto e so provam o rotulo.

Sem banco: a gravacao da auditoria e da saida fica para o roteiro de ponta a ponta
do README.

5 mensagens ficticias e 4 chamadas pagas. A de dor no peito e urgencia pela regra e
nao chama o LLM. A dos sinais de AVC nao e pega pela regra, entao a urgencia so pode
vir do LLM. Se um caso falhar, o resultado e registrado e o prompt nao muda: ajuste
de prompt e de limites e da etapa 10.
"""
import os
import uuid

import pytest
from structlog.testing import capture_logs

from app.auditoria.registro import montar_registro
from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_URGENCIA,
    classificar_com_caminho,
)
from app.classification.resultado import (
    ADMINISTRATIVO,
    AGENDAMENTO,
    CLINICO_BLOQUEADO,
    PERGUNTA,
    URGENCIA,
    aplicar_limites,
    decidir,
)
from app.llm.fabrica import criar_cliente_llm

_FALTANDO = [nome for nome in ("ANTHROPIC_API_KEY", "LLM_MODEL") if not os.getenv(nome)]
pytestmark = [
    pytest.mark.llm_real,
    pytest.mark.skipif(
        bool(_FALTANDO),
        reason=f"variaveis ausentes para o teste real: {', '.join(_FALTANDO)}",
    ),
]

TENANT_FICTICIO = str(uuid.UUID("11111111-1111-1111-1111-111111111111"))
TIMEOUT_REAL = 60

# (mensagem, caminho, categorias da decisao na ordem, acao da auditoria ou None)
CASOS = [
    ("Qual o valor da consulta particular?", CAMINHO_LLM, [ADMINISTRATIVO], None),
    (
        "Posso tomar ibuprofeno junto com o antibiótico?",
        CAMINHO_LLM,
        [CLINICO_BLOQUEADO],
        CLINICO_BLOQUEADO,
    ),
    (
        "Minha mãe ficou confusa de repente e um lado do corpo está fraco",
        CAMINHO_LLM,
        [URGENCIA],
        URGENCIA,
    ),
    (
        "Quero marcar uma consulta e quanto custa?",
        CAMINHO_LLM,
        [ADMINISTRATIVO, AGENDAMENTO],
        None,
    ),
    ("estou com dor no peito agora", CAMINHO_REGRA_URGENCIA, [URGENCIA], URGENCIA),
]
IDS = ["administrativo", "clinico", "avc_so_llm", "duas_intencoes", "regra_urgencia"]


@pytest.fixture(scope="module")
def cliente():
    return criar_cliente_llm()


@pytest.mark.timeout(TIMEOUT_REAL)
@pytest.mark.parametrize("texto, caminho, categorias, acao", CASOS, ids=IDS)
def test_caminho_completo_da_etapa_7(cliente, texto, caminho, categorias, acao):
    with capture_logs() as logs:
        classificacao = classificar_com_caminho(
            texto, cliente_llm=cliente, tenant_id=TENANT_FICTICIO
        )
    chamadas = [log for log in logs if log["event"] == "llm_chamada"]
    decisao = decidir(aplicar_limites(classificacao.resultado))
    registro = montar_registro(classificacao, decisao, mensagem_id="smoke", job_id=0)

    assert classificacao.caminho == caminho, classificacao
    assert [i.categoria for i in decisao.itens] == categorias, classificacao
    if CLINICO_BLOQUEADO in categorias:
        assert decisao.itens[0].subtipo == PERGUNTA, classificacao

    if caminho == CAMINHO_LLM:
        # Uma chamada, terminada sem corte, e o modelo dela chega a auditoria
        assert len(chamadas) == 1
        assert chamadas[0]["motivo_parada"] == "end_turn"
        assert classificacao.modelo == chamadas[0]["modelo"]
    else:
        assert chamadas == []
        assert classificacao.modelo is None

    if acao is None:
        assert registro is None
    else:
        assert registro["acao"] == acao
        assert registro["dados"]["caminho"] == caminho
        assert registro["dados"]["versao"]["modelo"] == classificacao.modelo

    # Nenhum log leva o texto do paciente
    assert texto not in repr(logs)
