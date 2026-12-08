"""Regras da resposta administrativa (tarefa 8.8). LLM falso, sem banco e sem API.

O bloco da clinica e trocado por um fixo, para isolar as regras do codigo. O bloco
real, lido do banco por tenant, e coberto em tests/integration.
"""
import json

import pytest
from structlog.testing import capture_logs

from app.conhecimento import resposta as modulo
from app.conhecimento.bloco import BlocoClinica
from app.conhecimento.resposta import (
    ESQUEMA_RESPOSTA,
    LIMITE_CARACTERES_RESPOSTA,
    MOTIVO_FATO_INEXISTENTE,
    MOTIVO_FATOS_VAZIOS,
    ORIGEM_LLM,
    ORIGEM_SEM_INFORMACAO,
    PROMPT_RESPOSTA,
    VERSAO_PROMPT,
    responder_duvida,
)
from app.llm.erros import ErroLLMPermanente, ErroLLMTransitorio
from app.mensagens.fixas import montar_sem_informacao
from tests.llm_falso import ClienteFalso

BLOCO = "Ficha da clínica\n[nome] Nome: Clínica Teste"
# IDs que o bloco fixo oferece, ja normalizados, como montar os entregaria
IDS_VALIDOS = frozenset({"nome", "info_1"})
PERGUNTA = "Quanto custa a consulta?"
TENANT = "t_resposta"
SEM_INFO = montar_sem_informacao()


@pytest.fixture(autouse=True)
def bloco_fixo(monkeypatch):
    monkeypatch.setattr(
        modulo,
        "montar_bloco",
        lambda session: BlocoClinica(
            texto=BLOCO, caracteres_texto_livre=0,
            tokens_estimados_texto_livre=0, tokens_estimados=10,
            ids_validos=IDS_VALIDOS,
        ),
    )


def _saida(resposta="A consulta custa R$ 250,00.", tem=True, falta=False, fatos=("nome",)):
    return json.dumps(
        {
            "resposta": resposta,
            "tem_informacao": tem,
            "falta_informacao": falta,
            "fatos_usados": list(fatos),
        }
    )


def _responder(cliente, **kwargs):
    return responder_duvida(None, PERGUNTA, cliente_llm=cliente, tenant_id=TENANT, **kwargs)


# --- a chamada -------------------------------------------------------------------


def test_chamada_leva_o_bloco_como_contexto_cacheado_e_a_pergunta_como_mensagem():
    cliente = ClienteFalso(texto=_saida())
    _responder(cliente)
    assert cliente.chamadas == [
        {
            "tenant_id": TENANT,
            "system": PROMPT_RESPOSTA,
            "mensagens": [{"role": "user", "content": PERGUNTA}],
            "ferramentas": None,
            "esquema_saida": ESQUEMA_RESPOSTA,
            "contexto_cacheado": f"<conteudo_clinica>\n{BLOCO}\n</conteudo_clinica>",
        }
    ]


def test_bloco_nao_vai_no_system():
    """O system tem autoridade de operador. O conteudo da clinica e dado (ADR 0015)."""
    cliente = ClienteFalso(texto=_saida())
    _responder(cliente)
    assert BLOCO not in cliente.chamadas[0]["system"]


def test_esquema_exige_os_quatro_campos_e_nada_mais():
    assert ESQUEMA_RESPOSTA["required"] == [
        "resposta", "tem_informacao", "falta_informacao", "fatos_usados"
    ]
    assert ESQUEMA_RESPOSTA["additionalProperties"] is False


# --- caminhos ----------------------------------------------------------------------


def test_com_informacao_usa_o_texto_do_modelo():
    resultado = _responder(ClienteFalso(texto=_saida("  A consulta custa R$ 250,00.  ")))
    assert resultado.texto == "A consulta custa R$ 250,00."
    assert (resultado.origem, resultado.motivo, resultado.parcial) == (ORIGEM_LLM, None, False)


def test_fatos_validos_normalizados_usam_o_texto_do_modelo():
    """Aceita o id com colchetes, com espaco e com maiuscula (P-068)."""
    resultado = _responder(ClienteFalso(texto=_saida(fatos=["[NOME]", " Info_1 "])))
    assert resultado.origem == ORIGEM_LLM
    assert resultado.fatos_usados == ("[NOME]", " Info_1 ")


def test_tem_informacao_sem_fato_vira_a_mensagem_fixa():
    """Rede da P-068: tem_informacao true com lista vazia nao vale o texto do modelo."""
    resultado = _responder(ClienteFalso(texto=_saida(fatos=[])))
    assert resultado.texto == SEM_INFO
    assert (resultado.origem, resultado.motivo) == (ORIGEM_SEM_INFORMACAO, MOTIVO_FATOS_VAZIOS)


def test_fato_inexistente_vira_a_mensagem_fixa():
    """Rede da P-068: id que nao esta no bloco vale como sem informacao."""
    resultado = _responder(ClienteFalso(texto=_saida(fatos=["estacionamento"])))
    assert resultado.texto == SEM_INFO
    assert resultado.motivo == MOTIVO_FATO_INEXISTENTE
    assert resultado.fatos_usados == ("estacionamento",)


def test_parcial_sem_fato_valido_vira_a_mensagem_fixa():
    """A rede vale tambem na resposta parcial."""
    resultado = _responder(ClienteFalso(texto=_saida(falta=True, fatos=["inexistente"])))
    assert (resultado.origem, resultado.motivo) == (ORIGEM_SEM_INFORMACAO, MOTIVO_FATO_INEXISTENTE)


def test_parcial_junta_a_resposta_e_a_oferta_fixa():
    resultado = _responder(ClienteFalso(texto=_saida(falta=True)))
    assert resultado.texto == (
        "A consulta custa R$ 250,00.\n\n" + montar_sem_informacao(parcial=True)
    )
    assert (resultado.origem, resultado.parcial) == (ORIGEM_LLM, True)


def test_destino_dado_vai_para_a_mensagem_fixa():
    resultado = _responder(ClienteFalso(texto=_saida(tem=False)), destino="a recepção")
    assert resultado.texto == montar_sem_informacao("a recepção")


@pytest.mark.parametrize(
    "texto, motivo_parada, motivo",
    [
        (_saida("", tem=False), "end_turn", "sem_informacao"),
        # tem_informacao falso vence, mesmo com texto: o texto do modelo e descartado
        (_saida("O estacionamento é gratuito.", tem=False), "end_turn", "sem_informacao"),
        (_saida(tem=False, falta=True), "end_turn", "sem_informacao"),
        (_saida(), "max_tokens", "motivo_parada"),
        (_saida(), "refusal", "motivo_parada"),
        ('{"resposta": "A consulta', "end_turn", "json"),
        ("", "end_turn", "json"),
        (json.dumps(["lista"]), "end_turn", "formato"),
        (json.dumps({"resposta": "x", "tem_informacao": True}), "end_turn", "formato"),
        # fatos_usados ausente ou de tipo errado tambem reprova no formato
        (json.dumps({"resposta": "x", "tem_informacao": True, "falta_informacao": False}), "end_turn", "formato"),
        (json.dumps({"resposta": "x", "tem_informacao": True, "falta_informacao": False, "fatos_usados": "nome"}), "end_turn", "formato"),
        (json.dumps({"resposta": "x", "tem_informacao": True, "falta_informacao": False, "fatos_usados": [1]}), "end_turn", "formato"),
        (json.dumps({"resposta": "x", "tem_informacao": "sim", "falta_informacao": False}), "end_turn", "formato"),
        (json.dumps({"resposta": 1, "tem_informacao": True, "falta_informacao": False}), "end_turn", "formato"),
        (_saida() [:-1] + ', "extra": 1}', "end_turn", "formato"),
        (_saida("   "), "end_turn", "vazia"),
        (_saida("x" * (LIMITE_CARACTERES_RESPOSTA + 1)), "end_turn", "longa"),
    ],
)
def test_saida_sem_resposta_valida_vira_a_mensagem_fixa(texto, motivo_parada, motivo):
    resultado = _responder(ClienteFalso(texto=texto, motivo_parada=motivo_parada))
    assert resultado.texto == SEM_INFO
    assert (resultado.origem, resultado.motivo) == (ORIGEM_SEM_INFORMACAO, motivo)


def test_resposta_no_limite_e_aceita():
    resultado = _responder(ClienteFalso(texto=_saida("x" * LIMITE_CARACTERES_RESPOSTA)))
    assert resultado.origem == ORIGEM_LLM


def test_erro_permanente_vira_a_mensagem_fixa_e_loga_erro():
    try:
        raise ErroLLMPermanente("AuthenticationError status=401") from KeyError("sdk")
    except ErroLLMPermanente as erro:
        falha = erro
    with capture_logs() as logs:
        resultado = _responder(ClienteFalso(erro=falha))
    assert resultado.texto == SEM_INFO
    assert resultado.motivo == "erro_permanente"
    erro_log = [log for log in logs if log["event"] == "resposta_administrativa_erro_permanente"]
    assert erro_log[0]["log_level"] == "error"
    assert erro_log[0]["erro_sdk"] == "KeyError"


def test_erro_transitorio_sobe_para_o_job_tentar_de_novo():
    with pytest.raises(ErroLLMTransitorio):
        _responder(ClienteFalso(erro=ErroLLMTransitorio("RateLimitError status=429")))


# --- log ---------------------------------------------------------------------------


def test_log_leva_codigos_e_nunca_a_pergunta_nem_a_resposta():
    with capture_logs() as logs:
        _responder(ClienteFalso(texto=_saida("RESPOSTA-SECRETA", falta=True)))
    assert logs == [
        {
            "event": "resposta_administrativa",
            "log_level": "info",
            "tenant_id": TENANT,
            "origem": ORIGEM_LLM,
            "motivo": None,
            "parcial": True,
            "fatos_usados": ["nome"],
            "versao_prompt": VERSAO_PROMPT,
        }
    ]
    assert PERGUNTA not in repr(logs) and "RESPOSTA-SECRETA" not in repr(logs)

