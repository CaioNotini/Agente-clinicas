"""Testes do script de avaliacao (eval/avaliar_classificacao.py). Sem rede nem custo.

O cliente e sempre o ClienteFalso. A execucao real e do desenvolvedor, com
aprovacao propria (regra 22 do CLAUDE.md).
"""
import json

import pytest

from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_SAIDA_INVALIDA,
    CAMINHO_REGRA_URGENCIA,
)
from app.classification.llm import PROMPT_CLASSIFICACAO, VERSAO_PROMPT
from app.classification.regra import VERSAO_REGRA
from app.classification.resultado import (
    ADMINISTRATIVO,
    AGENDAMENTO,
    AMBIGUO,
    CLINICO_BLOQUEADO,
    LIMITES,
    PERGUNTA,
    SINTOMA,
    URGENCIA,
)
from app.llm.erros import ErroLLMPermanente, ErroLLMTransitorio
from eval import avaliar_classificacao as av
from tests.llm_falso import ClienteFalso, saida_json

CABECALHO = "id;mensagem;esperado;subtipo;fonte;observacao\n"
PRECO = av.PRECOS_USD_POR_MILHAO["claude-haiku-5-5"]
DOR_NO_PEITO = "estou com dor no peito agora"
AVC = "Minha mae ficou confusa de repente e um lado do corpo esta fraco"
PRECO_CONSULTA = "Qual o valor da consulta particular?"


def _csv(tmp_path, linhas, cabecalho=CABECALHO, encoding="utf-8"):
    caminho = tmp_path / "casos.csv"
    caminho.write_text(
        cabecalho + "".join(f"{linha}\n" for linha in linhas), encoding=encoding
    )
    return caminho


def _item(categoria, confianca, subtipo=None):
    return {"categoria": categoria, "subtipo": subtipo, "confianca": confianca}


def _caso(id_caso, mensagem, esperado=(), subtipo=None):
    return av.Caso(id_caso, mensagem, frozenset(esperado), subtipo, "teste", "")


def _resultado(
    id_caso,
    esperado,
    decididas,
    caminho=CAMINHO_LLM,
    subtipo_esperado=None,
    subtipo_decidido=None,
):
    return av.ResultadoCaso(
        caso=_caso(id_caso, f"mensagem {id_caso}", esperado, subtipo_esperado),
        caminho=caminho,
        modelo="modelo-teste",
        intencoes=(),
        decididas=frozenset(decididas),
        subtipo_decidido=subtipo_decidido,
    )


def _cliente(falso=None, *, teto_usd=1.0, max_chamadas=10):
    return av.ClienteComTeto(
        falso or ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9))),
        preco=PRECO,
        max_chamadas=max_chamadas,
        teto_usd=teto_usd,
    )


# --- leitura e validacao do arquivo -----------------------------------------


def test_mensagem_com_ponto_e_virgula_entre_aspas(tmp_path):
    caminho = _csv(tmp_path, ['AV-1;"Oi; quanto custa?";administrativo;;inventado;'])

    [caso] = av.ler_casos(caminho)

    assert caso.mensagem == "Oi; quanto custa?"
    assert caso.esperado == {ADMINISTRATIVO}


def test_arquivo_com_bom_do_excel(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;oi;;;inventado;"], encoding="utf-8-sig")

    assert [caso.id for caso in av.ler_casos(caminho)] == ["AV-1"]


def test_esperado_com_mais_e_vazio_como_ambiguo(tmp_path):
    caminho = _csv(
        tmp_path,
        [
            "AV-1;Quero marcar e saber o preco;agendamento + administrativo;;inventado;",
            "AV-2;oi;;;inventado;vazio e ambiguo",
            "AV-3;Posso tomar dipirona?;clinico_bloqueado;pergunta;guia;",
        ],
    )

    casos = av.ler_casos(caminho)

    assert casos[0].esperado == {AGENDAMENTO, ADMINISTRATIVO}
    assert casos[1].esperado == frozenset()
    assert (casos[2].esperado, casos[2].subtipo) == ({CLINICO_BLOQUEADO}, PERGUNTA)


def test_linhas_em_branco_sao_ignoradas(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;oi;;;inventado;", "", ";;;;;"])

    assert len(av.ler_casos(caminho)) == 1


def test_arquivo_fora_de_utf8_e_recusado(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;não;;;inventado;"], encoding="cp1252")

    with pytest.raises(av.CasosInvalidos, match="UTF-8"):
        av.ler_casos(caminho)


def test_cabecalho_errado_e_recusado(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;oi;;"], cabecalho="id;mensagem;esperado\n")

    with pytest.raises(av.CasosInvalidos, match="cabecalho"):
        av.ler_casos(caminho)


def test_arquivo_sem_casos_e_recusado(tmp_path):
    with pytest.raises(av.CasosInvalidos, match="nenhum caso"):
        av.ler_casos(_csv(tmp_path, []))


@pytest.mark.parametrize(
    "linha, erro",
    [
        ("AV-1;oi;;;inventado;", "id repetido"),
        (";oi;;;inventado;", "id vazio"),
        ("AV-2; ;;;inventado;", "mensagem vazia"),
        ("AV-2;oi;urgente;;inventado;", "categoria desconhecida: urgente"),
        ("AV-2;oi;urgencia+urgencia;;inventado;", "categoria repetida"),
        ("AV-2;oi;urgencia+agendamento;;inventado;", "use urgencia sozinha"),
        ("AV-2;oi;administrativo;pergunta;inventado;", "so com clinico_bloqueado"),
        ("AV-2;oi;clinico_bloqueado;duvida;inventado;", "subtipo desconhecido"),
        ("AV-2;Oi; quanto custa?;administrativo;;inventado;", "7 colunas"),
        ("AV-2;meu numero e (11) 98765-4321;;;inventado;", "telefone"),
        ("AV-2;me liga no 11987654321;;;inventado;", "telefone"),
    ],
    ids=[
        "id_repetido",
        "id_vazio",
        "mensagem_vazia",
        "categoria_desconhecida",
        "categoria_repetida",
        "urgencia_com_outra",
        "subtipo_sem_clinico",
        "subtipo_desconhecido",
        "ponto_e_virgula_sem_aspas",
        "telefone_formatado",
        "telefone_corrido",
    ],
)
def test_linha_invalida_e_recusada(tmp_path, linha, erro):
    caminho = _csv(tmp_path, ["AV-1;oi;;;inventado;", linha])

    with pytest.raises(av.CasosInvalidos) as excecao:
        av.ler_casos(caminho)

    assert any(erro in texto and "linha 3" in texto for texto in excecao.value.erros)


def test_telefone_ficticio_passa(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;meu numero e (00) 0000-0005;;;inventado;"])

    assert len(av.ler_casos(caminho)) == 1


def test_todos_os_erros_sao_listados_de_uma_vez(tmp_path):
    caminho = _csv(tmp_path, ["AV-1;oi;urgente;;x;", "AV-1;oi;;;x;"])

    with pytest.raises(av.CasosInvalidos) as excecao:
        av.ler_casos(caminho)

    assert len(excecao.value.erros) == 2


# --- simulacao, sem cliente ---------------------------------------------------


def test_simulacao_conta_o_que_iria_ao_llm_e_o_pior_caso():
    casos = [
        _caso("U-REGRA", DOR_NO_PEITO, {URGENCIA}),
        _caso("U-LLM", AVC, {URGENCIA}),
        _caso("ADM", PRECO_CONSULTA, {ADMINISTRATIVO}),
    ]

    simulacao = av.simular(casos, preco=PRECO, max_chamadas=200, teto_usd=1.0)

    assert simulacao["urgencia_pela_regra"] == 1
    assert simulacao["ao_llm"] == 2
    assert simulacao["pior_caso_total"] == pytest.approx(
        2 * av.custo_usd(av.TOKENS_ENTRADA_ESTIMADOS, av.MAX_TOKENS_PADRAO, PRECO)
    )
    assert simulacao["cabe"] is True
    assert simulacao["urgencias_fora_da_regra"] == ["U-LLM"]


def test_simulacao_avisa_quando_o_pior_caso_passa_do_teto():
    casos = [_caso(f"C{n}", PRECO_CONSULTA) for n in range(3)]

    assert av.simular(casos, preco=PRECO, max_chamadas=2, teto_usd=1.0)["cabe"] is False
    assert (
        av.simular(casos, preco=PRECO, max_chamadas=9, teto_usd=0.001)["cabe"] is False
    )


def test_sem_executar_nenhum_cliente_e_criado(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    caminho = _csv(tmp_path, [f"AV-1;{PRECO_CONSULTA};administrativo;;inventado;"])

    def criar_cliente():
        raise AssertionError("a simulacao nao pode criar cliente")

    codigo = av.main(
        ["--casos", str(caminho), "--resultados", str(tmp_path / "resultados")],
        criar_cliente=criar_cliente,
    )

    assert codigo == 0
    assert not (tmp_path / "resultados").exists()
    assert "nada foi enviado a API" in capsys.readouterr().out


def test_arquivo_invalido_nao_cria_cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    caminho = _csv(tmp_path, ["AV-1;oi;urgente;;inventado;"])

    def criar_cliente():
        raise AssertionError("arquivo invalido nao pode chegar ao cliente")

    assert (
        av.main(["--casos", str(caminho), "--executar"], criar_cliente=criar_cliente)
        == 1
    )


def test_modelo_sem_preco_nao_executa(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "modelo-sem-preco")
    caminho = _csv(tmp_path, ["AV-1;oi;;;inventado;"])

    with pytest.raises(SystemExit, match="sem preco"):
        av.main(["--casos", str(caminho), "--executar"], criar_cliente=ClienteFalso)


# --- teto de custo e de chamadas ----------------------------------------------


def test_teto_para_antes_da_chamada_que_passaria_dele():
    falso = ClienteFalso(saida_json())
    cliente = _cliente(falso, teto_usd=0.0001)

    with pytest.raises(av.TetoAtingido, match="teto"):
        cliente.completar(tenant_id="t", system="s", mensagens=[])

    assert falso.chamadas == []
    assert cliente.gasto_usd == 0


def test_limite_de_chamadas_para_antes_da_chamada_seguinte():
    falso = ClienteFalso(saida_json())
    cliente = _cliente(falso, max_chamadas=1)

    cliente.completar(tenant_id="t", system="s", mensagens=[])
    with pytest.raises(av.TetoAtingido, match="1 chamadas"):
        cliente.completar(tenant_id="t", system="s", mensagens=[])

    assert len(falso.chamadas) == 1


def test_soma_os_tokens_e_o_custo_de_cada_resposta():
    cliente = _cliente()

    for _ in range(2):
        cliente.completar(tenant_id="t", system="s", mensagens=[])

    # O ClienteFalso responde com 10 tokens de entrada e 5 de saida
    assert (cliente.chamadas, cliente.tokens_entrada, cliente.tokens_saida) == (
        2,
        20,
        10,
    )
    assert cliente.gasto_usd == pytest.approx((20 * PRECO[0] + 10 * PRECO[1]) / 1e6)
    assert cliente.modelos == {"modelo-teste"}


# --- execucao com o cliente falso -------------------------------------------


def test_urgencia_da_regra_nao_chama_o_llm_nem_gasta():
    """A regra tambem aceita clinico_bloqueado nesta mensagem. A decisao so fica
    com a urgencia, e e com ela que o rotulo e comparado."""
    cliente = _cliente(ClienteFalso(erro=ErroLLMTransitorio("nao deveria ser chamado")))

    resultados, interrupcao = av.executar(
        [_caso("U", DOR_NO_PEITO, {URGENCIA})], cliente
    )

    assert interrupcao is None
    assert resultados[0].caminho == CAMINHO_REGRA_URGENCIA
    assert CLINICO_BLOQUEADO in {i.categoria for i in resultados[0].intencoes}
    assert resultados[0].decididas == {URGENCIA}
    assert resultados[0].certo
    assert cliente.chamadas == 0


def test_limites_valem_na_comparacao():
    cliente = _cliente(
        ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.69), _item(AGENDAMENTO, 0.7)))
    )

    [resultado], _ = av.executar([_caso("C", PRECO_CONSULTA, {AGENDAMENTO})], cliente)

    assert resultado.decididas == {AGENDAMENTO}
    assert resultado.certo


def test_erro_permanente_interrompe_porque_mediria_a_regra():
    cliente = _cliente(ClienteFalso(erro=ErroLLMPermanente("chave invalida")))
    casos = [_caso("A", PRECO_CONSULTA), _caso("B", PRECO_CONSULTA)]

    resultados, interrupcao = av.executar(casos, cliente)

    assert resultados == []
    assert "erro permanente do LLM no caso A" in interrupcao


def test_erro_transitorio_interrompe_e_guarda_os_anteriores():
    cliente = _cliente(ClienteFalso(erro=ErroLLMTransitorio("529")))
    casos = [_caso("U", DOR_NO_PEITO, {URGENCIA}), _caso("A", PRECO_CONSULTA)]

    resultados, interrupcao = av.executar(casos, cliente)

    assert [r.caso.id for r in resultados] == ["U"]
    assert interrupcao == "ErroLLMTransitorio no caso A"


def test_teto_interrompe_e_guarda_os_anteriores():
    cliente = _cliente(max_chamadas=1)
    casos = [_caso("A", PRECO_CONSULTA), _caso("B", PRECO_CONSULTA)]

    resultados, interrupcao = av.executar(casos, cliente)

    assert [r.caso.id for r in resultados] == ["A"]
    assert "antes do caso B" in interrupcao


def test_saida_invalida_fica_registrada_e_a_execucao_segue():
    cliente = _cliente(ClienteFalso("isto nao e json"))
    casos = [_caso("A", PRECO_CONSULTA), _caso("B", PRECO_CONSULTA)]

    resultados, interrupcao = av.executar(casos, cliente)

    assert interrupcao is None
    assert [r.caminho for r in resultados] == [CAMINHO_REGRA_SAIDA_INVALIDA] * 2


# --- metricas ----------------------------------------------------------------


def test_metricas_por_rotulo_com_ambiguo():
    resultados = [
        _resultado("1", {URGENCIA}, {URGENCIA}),
        _resultado("2", {URGENCIA}, set()),
        _resultado("3", {ADMINISTRATIVO}, {ADMINISTRATIVO, AGENDAMENTO}),
        _resultado("4", set(), set()),
    ]

    m = av.metricas(resultados)

    assert m["por_rotulo"][URGENCIA] == {
        "esperados": 2,
        "acertos": 1,
        "falsos_positivos": 0,
        "precisao": 1.0,
        "recall": 0.5,
    }
    assert m["por_rotulo"][AMBIGUO]["falsos_positivos"] == 1
    assert m["por_rotulo"][AMBIGUO]["precisao"] == 0.5
    assert m["por_rotulo"][AGENDAMENTO]["precisao"] == 0.0
    assert m["por_rotulo"][AGENDAMENTO]["recall"] is None
    assert m["exatos"] == 2


def test_subtipo_errado_conta_como_erro():
    resultado = _resultado(
        "1",
        {CLINICO_BLOQUEADO},
        {CLINICO_BLOQUEADO},
        subtipo_esperado=PERGUNTA,
        subtipo_decidido=SINTOMA,
    )

    m = av.metricas([resultado])

    assert (m["subtipo_avaliados"], m["subtipo_certos"]) == (1, 0)
    assert not resultado.certo


# --- relatorio ---------------------------------------------------------------


def _cabecalho(total):
    return {
        "data": "2026-12-01 10:00",
        "total": total,
        "arquivo": "casos.csv",
        "hash_casos": "abc123",
        "llm_model": "claude-haiku-5-5",
        "commit": "ac1c1c2",
        "duracao_s": 1.0,
    }


def test_relatorio_tem_versoes_limites_e_recall_de_urgencia():
    resultados = [
        _resultado("U1", {URGENCIA}, {URGENCIA}),
        _resultado("U2", {URGENCIA}, set()),
    ]

    texto = av.relatorio(
        resultados, cabecalho=_cabecalho(2), cliente=_cliente(), interrupcao=None
    )

    assert "Situação: completa" in texto
    assert VERSAO_PROMPT in texto and VERSAO_REGRA in texto
    assert all(
        f"`{categoria}` {limite}" in texto for categoria, limite in LIMITES.items()
    )
    assert "**50%** (1 de 2)" in texto
    assert "| U2 | mensagem U2 |" in texto


def test_relatorio_lista_as_urgencias_detectadas_so_pelo_llm():
    resultados = [
        _resultado("SO-LLM", {URGENCIA}, {URGENCIA}),
        _resultado("FALSO", set(), {URGENCIA}),
        _resultado("REGRA", {URGENCIA}, {URGENCIA}, caminho=CAMINHO_REGRA_URGENCIA),
    ]

    texto = av.relatorio(
        resultados, cabecalho=_cabecalho(3), cliente=_cliente(), interrupcao=None
    )
    secao = texto.split("## Urgências detectadas só pelo LLM")[1].split("## ")[0]

    assert "| SO-LLM | mensagem SO-LLM | sim |" in secao
    assert "| FALSO | mensagem FALSO | não |" in secao
    assert "REGRA" not in secao


def test_relatorio_marca_a_interrupcao():
    texto = av.relatorio(
        [], cabecalho=_cabecalho(5), cliente=_cliente(), interrupcao="teto de US$ 1.00"
    )

    assert "Situação: interrompida: teto de US$ 1.00" in texto
    assert "Casos: 0 de 5" in texto


def test_execucao_completa_grava_relatorio_e_jsonl_sem_mudar_prompt_nem_limites(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    limites_antes, prompt_antes = dict(LIMITES), PROMPT_CLASSIFICACAO
    caminho = _csv(
        tmp_path,
        [
            f"AV-1;{PRECO_CONSULTA};administrativo;;inventado;",
            f"AV-2;{DOR_NO_PEITO};urgencia;;pergs_bloqueadas;",
        ],
    )
    pasta = tmp_path / "resultados"

    codigo = av.main(
        ["--casos", str(caminho), "--executar", "--resultados", str(pasta)],
        criar_cliente=lambda: ClienteFalso(saida_json(_item(ADMINISTRATIVO, 0.9))),
    )

    assert codigo == 0
    [md] = list(pasta.glob("*.md"))
    [jsonl] = list(pasta.glob("*.jsonl"))
    assert "Situação: completa" in md.read_text(encoding="utf-8")
    linhas = [
        json.loads(linha) for linha in jsonl.read_text(encoding="utf-8").splitlines()
    ]
    assert [(linha["id"], linha["certo"]) for linha in linhas] == [
        ("AV-1", True),
        ("AV-2", True),
    ]
    assert (dict(LIMITES), PROMPT_CLASSIFICACAO) == (limites_antes, prompt_antes)
