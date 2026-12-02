"""Verificador de docs/ (scripts/verificar_docs.py). Cada teste monta uma pasta falsa."""
import pytest

from scripts import verificar_docs as vd


@pytest.fixture(autouse=True)
def donos_da_pasta_falsa(monkeypatch):
    # A pasta falsa define D e Q em arquitetura.md. Os donos reais mudam com a
    # reorganização dos docs, e os testes não dependem disso.
    monkeypatch.setattr(
        vd,
        "DONOS_ID",
        {"P": "docs/pendencias.md", "Q": "docs/arquitetura.md", "D": "docs/arquitetura.md"},
    )

CAB = "```\nPapel: teste\nEntrada: docs/status.md\nRelaciona-se com: nada\n```\n\n"


def escrever(raiz, rel, texto, cabecalho=True):
    caminho = raiz / rel
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text((CAB if cabecalho else "") + texto, encoding="utf-8")


def base(raiz):
    """Estado valido: status -> arquitetura -> a, com IDs e ancora acentuada."""
    escrever(raiz, "docs/status.md", "[arq](arquitetura.md#3-decisões) e D-01 e Q-01\n")
    escrever(
        raiz,
        "docs/arquitetura.md",
        "## 3. Decisões\n\n| D-01 | x |\n| Q-01 | ver D-01 |\n\n[a](sub/a.md)\n",
    )
    escrever(raiz, "docs/sub/a.md", "texto [volta](../arquitetura.md#3-decisões)\n")


def tipos(raiz, alerta=False):
    return [p.tipo for p in vd.verificar(raiz) if p.alerta == alerta]


def test_estado_valido_sem_erros(tmp_path):
    base(tmp_path)
    assert vd.verificar(tmp_path) == []
    assert vd.main(["--raiz", str(tmp_path)]) == 0


def test_link_quebrado(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "[x](nao_existe.md)\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.arquivo, p.linha) for p in problemas] == [
        (vd.LINK_QUEBRADO, "docs/sub/a.md", 7)
    ]
    assert vd.main(["--raiz", str(tmp_path)]) == 1


def test_link_quebrado_com_texto_em_outra_linha(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "[texto longo\n](nao_existe.md)\n")
    assert tipos(tmp_path) == [vd.LINK_QUEBRADO]


def test_link_quebrado_no_claude_md(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "CLAUDE.md", "[x](docs/sumiu.md)\n", cabecalho=False)
    assert tipos(tmp_path) == [vd.LINK_QUEBRADO]


def test_link_para_fora_de_docs_e_url_externa(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "app/x.py", "", cabecalho=False)
    escrever(tmp_path, "docs/sub/a.md", "[c](../../app/x.py) [u](https://exemplo.com/a;b)\n")
    assert tipos(tmp_path) == []


def test_link_dentro_de_codigo_e_ignorado(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "```\n[x](sumiu.md)\n```\n`[y](sumiu.md)`\n")
    assert tipos(tmp_path) == []


def test_ancora_inexistente(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "[x](../arquitetura.md#4-stack)\n")
    assert tipos(tmp_path) == [vd.ANCORA]


def test_ancora_sem_acento_nao_casa_com_titulo_acentuado(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "[x](../arquitetura.md#3-decisoes)\n")
    assert tipos(tmp_path) == [vd.ANCORA]


def test_ancora_no_proprio_arquivo(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "## Título Um\n\n[ok](#título-um) [ruim](#título-dois)\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.linha) for p in problemas] == [(vd.ANCORA, 9)]


def test_ancora_de_titulo_repetido_recebe_sufixo(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "## Fim\n\n## Fim\n\n[a](#fim-1) [b](#fim-2)\n")
    problemas = vd.verificar(tmp_path)
    assert [p.mensagem for p in problemas] == ["#fim-2: título não encontrado"]


def test_titulo_dentro_de_codigo_nao_gera_ancora(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "```\n## Falso\n```\n[x](#falso)\n")
    assert tipos(tmp_path) == [vd.ANCORA]


def test_ancora_de_linha(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "app/x.py", "a\nb\nc\n", cabecalho=False)
    escrever(tmp_path, "docs/sub/a.md", "[ok](../../app/x.py#L2-L3) [ruim](../../app/x.py#L9)\n")
    problemas = vd.verificar(tmp_path)
    assert [p.mensagem for p in problemas] == ["../../app/x.py#L9: o arquivo tem 3 linhas"]


def test_cabecalho_ausente(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "Papel: x\n\ntexto\n", cabecalho=False)
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.mensagem) for p in problemas] == [
        (vd.CABECALHO, "falta Entrada:, Relaciona-se com:")
    ]


def test_cabecalho_fora_de_bloco_de_codigo_vale(tmp_path):
    base(tmp_path)
    escrever(
        tmp_path,
        "docs/sub/a.md",
        "Papel: x\nEntrada: docs/status.md\nRelaciona-se com: y\n",
        cabecalho=False,
    )
    assert tipos(tmp_path) == []


def test_arquivo_a_tres_cliques(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "[b](b.md)\n")
    escrever(tmp_path, "docs/sub/b.md", "fundo\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.arquivo) for p in problemas] == [(vd.ALCANCE, "docs/sub/b.md")]


def test_arquivo_sem_nenhum_link(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/orfao.md", "sozinho\n")
    assert tipos(tmp_path) == [vd.ALCANCE]


def test_caminho_solto_no_cabecalho_nao_conta_como_clique(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/status.md", "[arq](arquitetura.md) D-01 Q-01\n")
    escrever(tmp_path, "docs/orfao.md", "sozinho\n")
    escrever(
        tmp_path,
        "docs/status.md",
        "Papel: x\nEntrada: docs/status.md\nRelaciona-se com: orfao.md\n\n[arq](arquitetura.md) D-01 Q-01\n",
        cabecalho=False,
    )
    assert tipos(tmp_path) == [vd.ALCANCE]


def test_travessao_fora_de_codigo(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "um — dois\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.linha, p.mensagem) for p in problemas] == [(vd.PONTUACAO, 7, "travessão")]


def test_meia_risca_e_ponto_e_virgula(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "um – dois; tres\n")
    problemas = vd.verificar(tmp_path)
    assert [p.mensagem for p in problemas] == ["meia-risca, ponto e vírgula"]


def test_pontuacao_no_claude_md(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "CLAUDE.md", "regra; outra\n", cabecalho=False)
    assert tipos(tmp_path) == [vd.PONTUACAO]


def test_pontuacao_em_codigo_e_entidade_e_ignorada(tmp_path):
    base(tmp_path)
    escrever(
        tmp_path,
        "docs/sub/a.md",
        "```sql\nSELECT 1; -- x — y\n```\nuse `a; b` e&nbsp;c &#8212;\n",
    )
    assert tipos(tmp_path) == []


def test_id_citado_sem_definicao(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "ver Q-99\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.mensagem) for p in problemas] == [
        (vd.ID_INEXISTENTE, "Q-99 não está definido em docs/arquitetura.md")
    ]


def test_pendencia_sem_arquivo_dono(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "ver P-001\n")
    assert tipos(tmp_path) == [vd.ID_INEXISTENTE]


def test_pendencia_definida_no_dono(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/status.md", "[arq](arquitetura.md) [p](pendencias.md) D-01 Q-01 P-001\n")
    escrever(tmp_path, "docs/pendencias.md", "| P-001 | fazer |\n")
    assert tipos(tmp_path) == []


def test_id_definido_duas_vezes(tmp_path):
    base(tmp_path)
    escrever(
        tmp_path,
        "docs/arquitetura.md",
        "## 3. Decisões\n\n| D-01 | x |\n| D-01 | y |\n| Q-01 | z |\n\n[a](sub/a.md)\n",
    )
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.linha) for p in problemas] == [(vd.ID_DUPLICADO, 10)]


def test_id_definido_fora_do_dono(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "| Q-02 | copia |\n")
    problemas = vd.verificar(tmp_path)
    assert [(p.tipo, p.arquivo) for p in problemas] == [(vd.ID_FORA_DONO, "docs/sub/a.md")]


def test_id_dentro_de_codigo_e_ignorado(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "```\nQ-99\n```\n")
    assert tipos(tmp_path) == []


def test_status_longo_e_alerta_e_nao_reprova(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/status.md", "[arq](arquitetura.md) D-01 Q-01\n" + "linha\n" * 70)
    assert tipos(tmp_path) == []
    assert tipos(tmp_path, alerta=True) == [vd.STATUS_LONGO]
    assert vd.main(["--raiz", str(tmp_path)]) == 0


def test_relatorio_separa_erros_de_alertas(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/status.md", "[arq](arquitetura.md) D-01 Q-01 [x](sumiu.md)\n" + "l\n" * 70)
    texto = vd.relatorio(vd.verificar(tmp_path))
    erros, alertas = texto.split("ALERTAS")
    assert "ERROS: 1" in erros and vd.LINK_QUEBRADO in erros
    assert vd.STATUS_LONGO in alertas


def test_isentos_pulam_so_a_checagem_de_pontuacao(tmp_path):
    base(tmp_path)
    escrever(
        tmp_path,
        "docs/status.md",
        "[arq](arquitetura.md) D-01 Q-01 "
        "[d](arquivo/diagnosticos/r1.md) [p](principios.md) [v](arquivo/velho.md)\n",
    )
    escrever(tmp_path, "docs/arquivo/diagnosticos/r1.md", "um — dois; [x](sumiu.md)\n")
    escrever(tmp_path, "docs/principios.md", "regra; outra\n")
    escrever(tmp_path, "docs/arquivo/velho.md", "um — dois\n", cabecalho=False)
    verificador = vd.Verificador(tmp_path)
    problemas = verificador.executar()
    assert sorted((p.tipo, p.arquivo) for p in problemas) == [
        (vd.CABECALHO, "docs/arquivo/velho.md"),
        (vd.LINK_QUEBRADO, "docs/arquivo/diagnosticos/r1.md"),
    ]
    assert len(verificador.isentos) == 3
    assert "Isentos da checagem de travessão e ponto e vírgula: 3" in vd.relatorio(problemas, 3)


def test_pasta_com_nome_parecido_nao_e_isenta(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/status.md", "[arq](arquitetura.md) D-01 Q-01 [d](diagnosticos_novos.md)\n")
    escrever(tmp_path, "docs/diagnosticos_novos.md", "um — dois\n")
    assert tipos(tmp_path) == [vd.PONTUACAO]


def _pendencias(raiz, texto):
    escrever(raiz, "docs/status.md", "[arq](arquitetura.md) [p](pendencias.md) D-01 Q-01 P-001 P-002\n")
    escrever(raiz, "docs/pendencias.md", texto)


def test_pendencia_ativa_em_titulo_e_resolvida_em_tabela_existem(tmp_path):
    base(tmp_path)
    _pendencias(
        tmp_path,
        "## Etapa 9\n\n### P-001\n\ntexto\n\n## Resolvidas\n\n"
        "| ID | Data | Resumo | Resolvida em |\n| --- | --- | --- | --- |\n"
        "| P-002 | 2026-12-02 | curto | [ADR](status.md) |\n",
    )
    assert tipos(tmp_path) == []


def test_titulo_com_mais_texto_nao_define_id(tmp_path):
    base(tmp_path)
    _pendencias(tmp_path, "### P-001 e mais\n\n| P-002 | x |\n")
    problemas = vd.verificar(tmp_path)
    # P-001 fica sem definicao, citado no status.md e no proprio titulo.
    assert sorted((p.tipo, p.arquivo) for p in problemas) == [
        (vd.ID_INEXISTENTE, "docs/pendencias.md"),
        (vd.ID_INEXISTENTE, "docs/status.md"),
    ]


def test_pendencia_ativa_e_resolvida_ao_mesmo_tempo_e_duplicada(tmp_path):
    base(tmp_path)
    _pendencias(tmp_path, "### P-001\n\n| P-002 | x |\n\n## Resolvidas\n\n| P-001 | 2026-12-02 | x |\n")
    assert tipos(tmp_path) == [vd.ID_DUPLICADO]


def test_titulo_de_id_fora_do_dono(tmp_path):
    base(tmp_path)
    escrever(tmp_path, "docs/sub/a.md", "### Q-01\n")
    assert tipos(tmp_path) == [vd.ID_FORA_DONO]
