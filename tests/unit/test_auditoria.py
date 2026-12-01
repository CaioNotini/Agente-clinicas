"""Montagem da linha de log_auditoria (tarefa 7.4, ADR 0013). Funcoes puras, sem banco.

Cobre quando a mensagem e auditada (so pela decisao, com todas as combinacoes de
categorias), o conteudo de dados e a ausencia do texto e do telefone. A gravacao, a
conta, o fuso e o isolamento estao em tests/concurrency/test_processamento_classificacao.py.
"""
import itertools
import json
import re
from pathlib import Path

import pytest

from app.auditoria.registro import acao_auditada, montar_registro
from app.classification import regra
from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_URGENCIA,
    Classificacao,
)
from app.classification.llm import VERSAO_PROMPT
from app.classification.regra import VERSAO_REGRA, impressao_digital
from app.classification.resultado import (
    ADMINISTRATIVO,
    AGENDAMENTO,
    CLINICO_BLOQUEADO,
    ORIGEM_LLM,
    ORIGEM_REGRA,
    PERGUNTA,
    SINTOMA,
    URGENCIA,
    Intencao,
    ResultadoClassificacao,
    aplicar_limites,
    decidir,
)

CATEGORIAS = [URGENCIA, CLINICO_BLOQUEADO, ADMINISTRATIVO, AGENDAMENTO]
MENSAGEM_ID = "msg-teste-1"
JOB_ID = 42


def _intencao(categoria, confianca=None):
    subtipo = SINTOMA if categoria == CLINICO_BLOQUEADO else None
    return Intencao(categoria, subtipo=subtipo, confianca=confianca)


def _registro(resultado, caminho=CAMINHO_LLM, modelo="modelo-teste"):
    classificacao = Classificacao(resultado, caminho, modelo)
    decisao = decidir(aplicar_limites(resultado))
    return montar_registro(
        classificacao, decisao, mensagem_id=MENSAGEM_ID, job_id=JOB_ID
    )


def _acao_esperada(categorias):
    if URGENCIA in categorias:
        return URGENCIA
    if CLINICO_BLOQUEADO in categorias:
        return CLINICO_BLOQUEADO
    return None


# --- quando auditar: todas as combinacoes ------------------------------------

COMBINACOES = [
    combinacao
    for tamanho in range(len(CATEGORIAS) + 1)
    for combinacao in itertools.combinations(CATEGORIAS, tamanho)
]


@pytest.mark.parametrize(
    "categorias", COMBINACOES, ids=["+".join(c) or "vazia" for c in COMBINACOES]
)
def test_acao_segue_a_decisao_em_todas_as_combinacoes(categorias):
    resultado = ResultadoClassificacao(
        tuple(_intencao(c, 0.9) for c in categorias), ORIGEM_LLM
    )

    registro = _registro(resultado)

    esperada = _acao_esperada(categorias)
    if esperada is None:
        assert registro is None
    else:
        assert registro["acao"] == esperada


def test_ambiguo_nao_e_auditado():
    assert acao_auditada(decidir(())) is None


@pytest.mark.parametrize("categoria", [URGENCIA, CLINICO_BLOQUEADO])
def test_intencao_abaixo_do_limite_nao_e_auditada(categoria):
    """So as intencoes aceitas contam. 0,49 fica abaixo do limite de 0,5."""
    resultado = ResultadoClassificacao((_intencao(categoria, 0.49),), ORIGEM_LLM)

    assert _registro(resultado) is None


def test_no_limite_exato_e_auditada():
    resultado = ResultadoClassificacao((_intencao(CLINICO_BLOQUEADO, 0.5),), ORIGEM_LLM)

    assert _registro(resultado)["acao"] == CLINICO_BLOQUEADO


# --- conteudo da linha -------------------------------------------------------


def test_dados_tem_todos_os_campos_da_linha_autoexplicativa():
    resultado = ResultadoClassificacao(
        (
            Intencao(CLINICO_BLOQUEADO, subtipo=PERGUNTA, confianca=0.8),
            Intencao(ADMINISTRATIVO, confianca=0.9),
            Intencao(AGENDAMENTO, confianca=0.3),
        ),
        ORIGEM_LLM,
    )

    registro = _registro(resultado)
    dados = registro["dados"]

    assert set(dados) == {
        "mensagem_id",
        "mensagem_saida_id",
        "job_id",
        "origem",
        "caminho",
        "intencoes",
        "decisao",
        "versao",
    }
    assert dados["mensagem_id"] == MENSAGEM_ID
    # Clinico nao gera saida (tarefa 7.5)
    assert dados["mensagem_saida_id"] is None
    assert dados["job_id"] == JOB_ID
    assert dados["origem"] == ORIGEM_LLM
    assert dados["caminho"] == CAMINHO_LLM
    # A lista completa, inclusive a intencao abaixo do limite
    assert dados["intencoes"] == [
        {"categoria": CLINICO_BLOQUEADO, "subtipo": PERGUNTA, "confianca": 0.8},
        {"categoria": ADMINISTRATIVO, "subtipo": None, "confianca": 0.9},
        {"categoria": AGENDAMENTO, "subtipo": None, "confianca": 0.3},
    ]
    # A decisao: so as aceitas, na ordem de tratamento
    assert dados["decisao"] == [
        {"categoria": CLINICO_BLOQUEADO, "subtipo": PERGUNTA, "confianca": 0.8},
        {"categoria": ADMINISTRATIVO, "subtipo": None, "confianca": 0.9},
    ]
    assert dados["versao"] == {
        "regra": VERSAO_REGRA,
        "prompt": VERSAO_PROMPT,
        "modelo": "modelo-teste",
    }


def test_urgencia_da_regra_registra_caminho_e_confianca_vazia():
    resultado = ResultadoClassificacao(
        (Intencao(URGENCIA), Intencao(CLINICO_BLOQUEADO, subtipo=SINTOMA)),
        ORIGEM_REGRA,
    )

    registro = _registro(resultado, caminho=CAMINHO_REGRA_URGENCIA, modelo=None)

    assert registro["acao"] == URGENCIA
    assert registro["dados"]["origem"] == ORIGEM_REGRA
    assert registro["dados"]["caminho"] == CAMINHO_REGRA_URGENCIA
    assert registro["dados"]["versao"]["modelo"] is None
    # Com urgencia, a decisao so tem ela. A lista completa guarda o clinico
    assert registro["dados"]["decisao"] == [
        {"categoria": URGENCIA, "subtipo": None, "confianca": None}
    ]
    assert len(registro["dados"]["intencoes"]) == 2


def test_registro_leva_o_id_da_mensagem_de_saida():
    resultado = ResultadoClassificacao((Intencao(URGENCIA),), ORIGEM_REGRA)
    classificacao = Classificacao(resultado, CAMINHO_REGRA_URGENCIA)

    registro = montar_registro(
        classificacao,
        decidir(resultado.intencoes),
        mensagem_id=MENSAGEM_ID,
        job_id=JOB_ID,
        mensagem_saida_id="saida-1",
    )

    assert registro["dados"]["mensagem_saida_id"] == "saida-1"


def test_descricao_e_feita_so_de_codigos():
    resultado = ResultadoClassificacao((Intencao(URGENCIA),), ORIGEM_REGRA)

    registro = _registro(resultado, caminho=CAMINHO_REGRA_URGENCIA, modelo=None)

    assert registro["descricao"] == (
        "mensagem classificada como urgencia, origem regra, caminho regra_urgencia"
    )
    assert len(registro["descricao"]) <= 500


def test_linha_nao_tem_texto_nem_telefone():
    """montar_registro nao recebe o texto. Confere que nenhum campo o carrega."""
    resultado = ResultadoClassificacao(
        (Intencao(CLINICO_BLOQUEADO, subtipo=SINTOMA, confianca=0.9),), ORIGEM_LLM
    )

    registro = _registro(resultado)

    serializado = json.dumps(registro)
    assert "conteudo" not in serializado
    assert "telefone" not in serializado
    assert not re.search(r"\(\d{2}\) \d", serializado)


def test_dados_e_serializavel_em_json():
    resultado = ResultadoClassificacao((_intencao(URGENCIA, 0.7),), ORIGEM_LLM)

    dados = _registro(resultado)["dados"]

    assert json.loads(json.dumps(dados)) == dados


# --- versoes -------------------------------------------------------------------


@pytest.mark.parametrize("versao", [VERSAO_REGRA, VERSAO_PROMPT])
def test_versao_e_impressao_digital_de_12_hex(versao):
    assert re.fullmatch(r"[0-9a-f]{12}", versao)


def test_impressao_digital_nao_depende_da_quebra_de_linha():
    """O mesmo arquivo no Windows (CRLF) e na CI (LF) gera a mesma versao."""
    assert impressao_digital(b"linha 1\r\nlinha 2\r\n") == impressao_digital(
        b"linha 1\nlinha 2\n"
    )


def test_impressao_digital_muda_com_o_codigo():
    assert impressao_digital(b"x = 1\n") != impressao_digital(b"x = 2\n")


def test_versao_da_regra_e_a_do_arquivo_atual():
    assert VERSAO_REGRA == impressao_digital(Path(regra.__file__).read_bytes())
