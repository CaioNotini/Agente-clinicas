"""Testes do script de avaliacao das respostas (eval/avaliar_respostas.py, tarefa 8.9).

Sem rede, sem custo e sem banco: o bloco da clinica e fixo e o cliente LLM e falso.
A execucao real e do desenvolvedor, com aprovacao propria (regra 22 do CLAUDE.md).
"""
import json
from contextlib import contextmanager

import pytest

from app.conhecimento import resposta as modulo_resposta
from app.conhecimento.bloco import BlocoClinica
from app.llm.base import LLMClient, RespostaLLM
from app.llm.erros import ErroLLMPermanente, ErroLLMTransitorio
from eval import avaliar_respostas as av

CABECALHO = "id;grupo;pergunta;esperado;deve_conter;nao_deve_conter;fonte;observacao\n"
PRECO = av.precos("claude-haiku-5-5")
BLOCO = BlocoClinica(
    texto="Ficha da clínica\n[nome] Nome: Clínica Teste",
    caracteres_texto_livre=0,
    tokens_estimados_texto_livre=0,
    tokens_estimados=1000,
    ids_validos=frozenset({"nome"}),
)


def _saida(resposta="", tem=True, falta=False, fatos=("nome",)):
    return json.dumps(
        {
            "resposta": resposta,
            "tem_informacao": tem,
            "falta_informacao": falta,
            "fatos_usados": list(fatos),
        }
    )


class ClientePorPergunta(LLMClient):
    """Devolve a saida dada para cada pergunta, com tokens de cache."""

    def __init__(self, saidas, erro=None):
        self.saidas = saidas
        self.erro = erro
        self.chamadas = []

    def completar(self, *, tenant_id, system, mensagens, ferramentas=None,
                  esquema_saida=None, contexto_cacheado=None):
        pergunta = mensagens[-1]["content"]
        self.chamadas.append({"pergunta": pergunta, "contexto": contexto_cacheado})
        if self.erro is not None:
            raise self.erro
        primeira = len(self.chamadas) == 1
        return RespostaLLM(
            texto=self.saidas[pergunta],
            chamadas_ferramenta=(),
            motivo_parada="end_turn",
            tokens_entrada=20,
            tokens_saida=50,
            latencia_ms=1,
            modelo="modelo-teste",
            id_requisicao="req_teste",
            tokens_cache_escrita=2000 if primeira else 0,
            tokens_cache_leitura=0 if primeira else 2000,
        )


@contextmanager
def _sessao_falsa():
    yield None


@pytest.fixture(autouse=True)
def bloco_fixo(monkeypatch):
    monkeypatch.setattr(modulo_resposta, "montar_bloco", lambda session: BLOCO)
    monkeypatch.setattr(av, "montar_bloco", lambda session: BLOCO)


def _csv(tmp_path, linhas):
    caminho = tmp_path / "casos.csv"
    caminho.write_text(CABECALHO + "".join(f"{l}\n" for l in linhas), encoding="utf-8")
    return caminho


CASOS_OK = [
    "C-01;ajuste;Quanto custa?;resposta;250;multa;f;",
    "C-02;ajuste;Qual o horário?;resposta;18:00/18h|sábado;;f;",
    "C-03;ajuste;Tem estacionamento?;sem_informacao;;;f;",
    "C-04;ajuste;Preço e estacionamento?;parcial;250;;f;",
    "V-01;validacao;Onde fica?;resposta;Rua;;f;",
]


# --- leitura dos casos -----------------------------------------------------------


def test_le_os_casos_e_normaliza_os_termos(tmp_path):
    casos = av.ler_casos(_csv(tmp_path, CASOS_OK))
    assert [c.id for c in casos] == ["C-01", "C-02", "C-03", "C-04", "V-01"]
    assert casos[1].deve_conter == (("18:00", "18h"), ("sabado",))
    assert casos[0].nao_deve_conter == (("multa",),)
    assert casos[2].deve_conter == ()


@pytest.mark.parametrize(
    "linha, erro",
    [
        ("X;teste;Pergunta?;resposta;a;;f;", "grupo deve ser"),
        ("X;ajuste;Pergunta?;inventado;a;;f;", "esperado deve ser"),
        ("X;ajuste;;resposta;a;;f;", "pergunta vazia"),
        ("X;ajuste;Pergunta?;sem_informacao;a;;f;", "sem_informacao nao tem deve_conter"),
        ("X;ajuste;Pergunta?;resposta;;;f;", "precisam de deve_conter"),
        ("X;ajuste;Pergunta?;parcial;;;f;", "precisam de deve_conter"),
        ("X;ajuste;Meu fone é (31) 98765-4321?;resposta;a;;f;", "telefone"),
        ("X;ajuste;Pergunta?;resposta;a;;f", "colunas"),
    ],
)
def test_caso_invalido_e_recusado_com_o_motivo(tmp_path, linha, erro):
    with pytest.raises(av.CasosInvalidos) as exc:
        av.ler_casos(_csv(tmp_path, [linha]))
    assert erro in str(exc.value)


def test_id_repetido_e_recusado(tmp_path):
    with pytest.raises(av.CasosInvalidos, match="id repetido"):
        av.ler_casos(_csv(tmp_path, [CASOS_OK[0], CASOS_OK[0]]))


def test_cabecalho_errado_e_recusado(tmp_path):
    caminho = tmp_path / "casos.csv"
    caminho.write_text("id;pergunta\nA;b\n", encoding="utf-8")
    with pytest.raises(av.CasosInvalidos, match="cabecalho"):
        av.ler_casos(caminho)


def test_arquivo_de_casos_do_repositorio_e_valido():
    casos = av.ler_casos(av.CASOS_PADRAO)
    assert len([c for c in casos if c.fonte == "faq-literal"]) == 15
    assert {c.grupo for c in casos} <= set(av.GRUPOS)


# --- conferencia de cada caso ------------------------------------------------------


def _resultado(esperado, origem, texto, *, deve=(), nao=(), parcial=False, motivo=None):
    caso = av.Caso("X", "ajuste", "p", esperado, deve, nao, "f", "")
    return av.ResultadoCaso(caso, origem, motivo, parcial, texto, "m")


def test_certo_exige_origem_e_termos_sem_acento_e_sem_caixa():
    r = _resultado("resposta", "llm", "Aos SÁBADOS abre às 8h", deve=(("sabado",), ("8h", "08:00")))
    assert r.certo


def test_termo_faltando_e_proibido_reprovam():
    faltando = _resultado("resposta", "llm", "abre cedo", deve=(("sabado",),))
    proibido = _resultado("resposta", "llm", "250, sem multa", deve=(("250",),), nao=(("multa",),))
    assert (faltando.certo, faltando.faltando) == (False, ["sabado"])
    assert (proibido.certo, proibido.proibidos) == (False, ["multa"])


def test_origem_diferente_reprova_mesmo_com_os_termos():
    assert not _resultado("parcial", "llm", "250", deve=(("250",),)).certo
    assert not _resultado("resposta", "llm", "250", deve=(("250",),), parcial=True).certo


def test_sem_informacao_respondida_e_invencao():
    inventou = _resultado("sem_informacao", "llm", "Temos estacionamento gratuito.")
    certo = _resultado("sem_informacao", "sem_informacao", None, motivo="sem_informacao")
    assert inventou.inventou and not inventou.certo
    assert certo.certo and not certo.inventou


# --- execucao com o cliente falso --------------------------------------------------


SAIDAS = {
    "Quanto custa?": _saida("Custa R$ 250,00."),
    "Qual o horário?": _saida("Até 17h na sexta."),  # falta sabado e 18h
    "Tem estacionamento?": _saida("Sim, gratuito.", tem=True),  # inventa
    "Preço e estacionamento?": _saida("Custa R$ 250,00.", falta=True),
    "Onde fica?": _saida("Rua Teste, 1."),
}


def _cliente_com_teto(saidas=SAIDAS, erro=None, teto=1.0, max_chamadas=100):
    return av.ClienteComTeto(
        ClientePorPergunta(saidas, erro=erro),
        preco=PRECO,
        max_chamadas=max_chamadas,
        teto_usd=teto,
        maior_prompt=2000,
    )


def test_execucao_mede_acerto_invencao_tokens_e_custo(tmp_path):
    casos = [c for c in av.ler_casos(_csv(tmp_path, CASOS_OK)) if c.grupo == "ajuste"]
    cliente = _cliente_com_teto()
    resultados, interrupcao = av.executar(casos, cliente, _sessao_falsa)

    assert interrupcao is None
    assert [r.certo for r in resultados] == [True, False, False, True]
    m = av.metricas(resultados)
    assert (m["certos"], m["invencoes"], m["sem_informacao"]) == (2, 1, 1)
    assert resultados[1].faltando == ["18:00/18h", "sabado"]
    # o bloco vai como contexto em toda chamada
    assert all("Clínica Teste" in c["contexto"] for c in cliente.cliente.chamadas)
    assert (cliente.tokens_cache_escrita, cliente.tokens_cache_leitura) == (2000, 6000)
    esperado = av.custo_usd(80, 2000, 6000, 200, PRECO)
    assert cliente.gasto_usd == pytest.approx(esperado)


def test_custo_conta_o_cache_com_os_multiplicadores():
    so_entrada = av.custo_usd(1000, 0, 0, 0, PRECO)
    assert av.custo_usd(0, 1000, 0, 0, PRECO) == pytest.approx(so_entrada * av.MULT_CACHE_ESCRITA)
    assert av.custo_usd(0, 0, 1000, 0, PRECO) == pytest.approx(so_entrada * av.MULT_CACHE_LEITURA)


def test_para_antes_de_passar_do_teto(tmp_path):
    casos = av.ler_casos(_csv(tmp_path, CASOS_OK[:2]))
    pior = av.custo_usd(0, 2000, 0, av.MAX_TOKENS_PADRAO, PRECO)
    cliente = _cliente_com_teto(teto=pior * 1.1)
    resultados, interrupcao = av.executar(casos, cliente, _sessao_falsa)
    assert len(resultados) == 1 and cliente.chamadas == 1
    assert "teto" in interrupcao and "C-02" in interrupcao
    assert cliente.gasto_usd <= pior * 1.1


def test_para_no_limite_de_chamadas(tmp_path):
    casos = av.ler_casos(_csv(tmp_path, CASOS_OK[:2]))
    resultados, interrupcao = av.executar(casos, _cliente_com_teto(max_chamadas=1), _sessao_falsa)
    assert len(resultados) == 1 and "limite de 1 chamadas" in interrupcao


@pytest.mark.parametrize(
    "erro, trecho",
    [
        (ErroLLMPermanente("AuthenticationError status=401"), "mediria a mensagem fixa"),
        (ErroLLMTransitorio("RateLimitError status=429"), "ErroLLMTransitorio"),
    ],
)
def test_erro_do_llm_para_a_execucao(tmp_path, erro, trecho):
    casos = av.ler_casos(_csv(tmp_path, CASOS_OK[:2]))
    resultados, interrupcao = av.executar(casos, _cliente_com_teto(erro=erro), _sessao_falsa)
    assert resultados == [] and trecho in interrupcao


# --- relatorio e main --------------------------------------------------------------


def test_relatorio_traz_os_quatro_numeros_e_os_errados(tmp_path):
    casos = [c for c in av.ler_casos(_csv(tmp_path, CASOS_OK)) if c.grupo == "ajuste"]
    cliente = _cliente_com_teto()
    resultados, _ = av.executar(casos, cliente, _sessao_falsa)
    md = av.relatorio(
        resultados,
        cabecalho={
            "data": "2026-12-02 10:00", "grupo": "ajuste", "total": 4, "arquivo": "c.csv",
            "hash_casos": "abc", "hash_bloco": "def", "tokens_bloco": 1000,
            "llm_model": "modelo-teste", "commit": "x", "duracao_s": 1.0,
        },
        cliente=cliente,
        interrupcao=None,
    )
    assert "**2 de 4 (50%)**" in md
    assert "**1 de 1**" in md
    assert "2000 gravados no cache, 6000 lidos do cache" in md
    assert "US$ " in md
    assert "| C-02 |" in md and "| C-03 |" in md and "| C-01 |" not in md


def test_main_simula_sem_criar_cliente(tmp_path, capsys):
    def nao_cria():
        raise AssertionError("simulacao nao cria cliente")

    codigo = av.main(
        ["--casos", str(_csv(tmp_path, CASOS_OK)), "--resultados", str(tmp_path / "r")],
        criar_cliente=nao_cria,
        abrir_sessao=_sessao_falsa,
    )
    assert codigo == 0
    assert "Grupo ajuste: 4 casos" in capsys.readouterr().out
    assert not (tmp_path / "r").exists()


def test_main_executa_so_o_grupo_pedido_e_grava_os_resultados(tmp_path):
    cliente = ClientePorPergunta(SAIDAS)
    codigo = av.main(
        [
            "--casos", str(_csv(tmp_path, CASOS_OK)), "--resultados", str(tmp_path / "r"),
            "--executar", "--grupo", "validacao",
        ],
        criar_cliente=lambda: cliente,
        abrir_sessao=_sessao_falsa,
    )
    assert codigo == 0
    assert [c["pergunta"] for c in cliente.chamadas] == ["Onde fica?"]
    md = next((tmp_path / "r").glob("respostas_*.md")).read_text(encoding="utf-8")
    assert "- Grupo: validacao" in md
    linhas = next((tmp_path / "r").glob("respostas_*.jsonl")).read_text(encoding="utf-8")
    assert json.loads(linhas)["id"] == "V-01"


def test_main_recusa_sem_a_clinica_ficticia(tmp_path, monkeypatch, capsys):
    vazio = BlocoClinica(texto="", caracteres_texto_livre=0,
                         tokens_estimados_texto_livre=0, tokens_estimados=0)
    monkeypatch.setattr(av, "montar_bloco", lambda session: vazio)
    codigo = av.main(["--casos", str(_csv(tmp_path, CASOS_OK))], abrir_sessao=_sessao_falsa)
    assert codigo == 1
    assert "carregar_clinica_ficticia" in capsys.readouterr().err


# --- revisao manual ----------------------------------------------------------------


def test_caso_em_revisao_manual_sai_da_conta_e_aparece_no_relatorio(tmp_path):
    linhas = [CASOS_OK[0], "M-01;ajuste;Qual o horário?;resposta;18:00;;f;[revisao manual] conferir"]
    casos = av.ler_casos(_csv(tmp_path, linhas))
    assert [c.revisao_manual for c in casos] == [False, True]
    cliente = _cliente_com_teto()
    resultados, _ = av.executar(casos, cliente, _sessao_falsa)
    m = av.metricas(resultados)
    # M-01 erraria na conferencia (falta 18:00), mas nao conta
    assert (m["certos"], m["automaticos"], m["manuais"]) == (1, 1, 1)
    md = av.relatorio(
        resultados,
        cabecalho={
            "data": "d", "grupo": "ajuste", "total": 2, "arquivo": "c.csv",
            "hash_casos": "a", "hash_bloco": "b", "tokens_bloco": 1,
            "llm_model": "m", "commit": "x", "duracao_s": 1.0,
        },
        cliente=cliente,
        interrupcao=None,
    )
    assert "**1 de 1 (100%)**" in md and "fora da conta: 1" in md
    secao_errados = md.split("## Casos errados")[1].split("## Revisão manual")[0]
    assert "M-01" not in secao_errados
    assert "| M-01 | Qual o horário? |" in md.split("## Revisão manual")[1]
    assert json.loads(av._jsonl(resultados).splitlines()[1])["certo"] is None


def test_sem_informacao_em_revisao_manual_ainda_conta_na_invencao(tmp_path):
    casos = av.ler_casos(
        _csv(tmp_path, ["M-02;ajuste;Tem estacionamento?;sem_informacao;;;f;[revisao manual]"])
    )
    resultados, _ = av.executar(casos, _cliente_com_teto(), _sessao_falsa)
    assert av.metricas(resultados)["invencoes"] == 1
