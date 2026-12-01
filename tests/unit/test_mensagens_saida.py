"""Id das mensagens gravadas como saida (tarefa 7.5). Sem banco.

A gravacao, a conta, a transacao e o isolamento estao em
tests/concurrency/test_processamento_classificacao.py.
"""
import re

from app.mensagens.saida import TIPO_URGENCIA, id_saida

TENANT_A = "11111111-1111-1111-1111-111111111111"
TENANT_B = "22222222-2222-2222-2222-222222222222"
# Outro tipo de saida para a mesma entrada, como a oferta de aviso da 9.5
OUTRO_TIPO = "oferta_aviso_urgencia"


def test_id_e_deterministico():
    assert id_saida(TENANT_A, "msg-1", TIPO_URGENCIA) == id_saida(
        TENANT_A, "msg-1", TIPO_URGENCIA
    )


def test_id_muda_com_a_mensagem_de_entrada():
    assert id_saida(TENANT_A, "msg-1", TIPO_URGENCIA) != id_saida(
        TENANT_A, "msg-2", TIPO_URGENCIA
    )


def test_id_muda_com_o_tenant():
    """mensagens.id e unico entre todas as clinicas. O mesmo id de entrada em duas
    clinicas nao pode gerar a mesma saida."""
    assert id_saida(TENANT_A, "msg-1", TIPO_URGENCIA) != id_saida(
        TENANT_B, "msg-1", TIPO_URGENCIA
    )


def test_id_muda_com_o_tipo_da_saida():
    """A mesma entrada pode gerar duas saidas de tipos diferentes sem colisao."""
    assert id_saida(TENANT_A, "msg-1", TIPO_URGENCIA) != id_saida(
        TENANT_A, "msg-1", OUTRO_TIPO
    )


def test_separador_dentro_do_id_de_entrada_nao_gera_colisao():
    """Com os campos colados por ":", ("a:b", "c") e ("a", "b:c") dariam o mesmo nome."""
    assert id_saida(TENANT_A, "a:b", "c") != id_saida(TENANT_A, "a", "b:c")


def test_id_cabe_na_coluna_e_nao_carrega_a_entrada():
    saida = id_saida(TENANT_A, "wamid.mensagem-da-meta", TIPO_URGENCIA)

    # mensagens.id e String(100)
    assert re.fullmatch(r"[0-9a-f]{32}", saida)
    assert "wamid" not in saida
