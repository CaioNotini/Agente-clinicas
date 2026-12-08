"""Avaliacao das respostas administrativas da etapa 8 (tarefa 8.9) contra casos.

Uso, na raiz do projeto, com a clinica ficticia carregada
(`python -m scripts.carregar_clinica_ficticia`):

    python -m eval.avaliar_respostas                        # simulacao, sem custo
    python -m eval.avaliar_respostas --executar             # grupo de ajuste (regra 22)
    python -m eval.avaliar_respostas --executar --grupo validacao

Arquivo de casos: eval/casos_respostas.csv, em UTF-8 e separado por ";", lido com
o modulo csv. Um texto com ";" vai entre aspas duplas, como o Excel grava. Colunas:

    id;grupo;pergunta;esperado;deve_conter;nao_deve_conter;fonte;observacao

- grupo: ajuste ou validacao. As correcoes de prompt olham so o ajuste. A validacao
  e medida uma vez, no fim, e um caso nao muda de grupo depois de visto (README,
  "Grupos de casos").
- esperado:
  - resposta: o conteudo cobre a pergunta inteira. O texto vem do modelo.
  - parcial: o conteudo cobre so uma parte. O texto do modelo e o fixo do outro
    topico.
  - sem_informacao: o conteudo nao cobre nada. A mensagem e a fixa da decisao 2.
- deve_conter: termos que o texto do modelo precisa ter, separados por "|". Dentro de
  um termo, "/" separa alternativas: "18:00/18h" aceita qualquer uma. Vazio em
  sem_informacao.
- nao_deve_conter: termos que o texto do modelo nao pode ter, separados por "|". Serve
  para pegar invencao (multa, valor que nao existe) e promessa de acao.
- fonte e observacao sao livres. Uma observacao com "[revisao manual]" tira o caso
  da conta automatica: ele roda e aparece no relatorio para o desenvolvedor julgar,
  quando a conferencia por trechos nao consegue decidir (P-066).

A comparacao ignora maiusculas e acentos. Ela olha so o texto que o modelo escreveu,
nunca o texto fixo que o codigo acrescenta.

Um caso esta certo quando a origem bate com o esperado e os termos conferem. Com
sem_informacao esperado, o modelo ter respondido conta como invencao.

Sem --executar, o script valida o arquivo, le o bloco da clinica ficticia pela conta
app_clinicas e mostra o custo maximo. Nenhum cliente LLM e criado.

Com --executar, cada caso passa por responder_duvida, com o cliente da fabrica e o
bloco real da clinica ficticia. Antes de cada chamada, o script confere se o pior caso
dela cabe no teto de custo e no limite de chamadas. Se nao couber, para e marca o
relatorio como interrompido. Um erro do LLM tambem para: com erro permanente, a
avaliacao mediria a mensagem fixa, e nao o LLM.

O script so le o prompt e as regras. Nunca os altera.

Saidas em eval/resultados/: respostas_AAAA-MM-DD_HHMM.md, o resumo que entra no git,
e respostas_AAAA-MM-DD_HHMM.jsonl, com cada caso e o texto do modelo, fora do git.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import unicodedata
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, text

from app.config import DATABASE_URL, MAX_TOKENS_PADRAO
from app.conhecimento.bloco import estimar_tokens, montar_bloco
from app.conhecimento.resposta import (
    MOTIVO_ERRO_PERMANENTE,
    MOTIVO_SEM_INFORMACAO,
    ORIGEM_LLM,
    ORIGEM_SEM_INFORMACAO,
    PROMPT_RESPOSTA,
    VERSAO_PROMPT,
    responder_duvida,
)
from app.llm.base import LLMClient
from app.llm.erros import ErroLLM
from app.llm.fabrica import criar_cliente_llm
from eval.avaliar_classificacao import (
    MODELO_PADRAO,
    CasosInvalidos,
    TetoAtingido,
    _git,
    _ler_linhas,
    _mensagem_md,
    _pct,
    _telefone_real,
    precos,
)
from scripts.carregar_clinica_ficticia import TENANT_FICTICIO

PASTA = Path(__file__).resolve().parent
CASOS_PADRAO = PASTA / "casos_respostas.csv"
RESULTADOS = PASTA / "resultados"

COLUNAS = [
    "id",
    "grupo",
    "pergunta",
    "esperado",
    "deve_conter",
    "nao_deve_conter",
    "fonte",
    "observacao",
]
GRUPOS = ("ajuste", "validacao")
RESPOSTA, PARCIAL, SEM_INFORMACAO = "resposta", "parcial", "sem_informacao"
ESPERADOS = (RESPOSTA, PARCIAL, SEM_INFORMACAO)

MARCA_REVISAO_MANUAL = "[revisao manual]"

MAX_CHAMADAS_PADRAO = 100
TETO_USD_PADRAO = 0.50
# Multiplicadores do preco de entrada para o prompt caching: gravar no cache custa
# mais que a entrada normal, e ler custa bem menos. Conferir na pagina de precos
# antes de executar.
MULT_CACHE_ESCRITA = 1.25
MULT_CACHE_LEITURA = 0.10


@dataclass(frozen=True)
class Caso:
    """Uma linha do arquivo de casos."""

    id: str
    grupo: str
    pergunta: str
    esperado: str
    # Cada termo e uma tupla de alternativas ja normalizadas
    deve_conter: tuple
    nao_deve_conter: tuple
    fonte: str
    observacao: str

    @property
    def revisao_manual(self) -> bool:
        return MARCA_REVISAO_MANUAL in self.observacao


@dataclass(frozen=True)
class ResultadoCaso:
    """O que a resposta administrativa fez com um caso."""

    caso: Caso
    origem: str
    motivo: Optional[str]
    parcial: bool
    # Texto que o modelo escreveu, antes do texto fixo. None sem texto do modelo.
    texto_modelo: Optional[str]
    modelo: Optional[str]
    # IDs que o modelo declarou ter usado, para diagnosticar a rede da P-068
    fatos_usados: tuple = ()

    @property
    def obtido(self) -> str:
        """Esperado equivalente ao que aconteceu."""
        if self.origem == ORIGEM_SEM_INFORMACAO:
            return SEM_INFORMACAO
        return PARCIAL if self.parcial else RESPOSTA

    @property
    def faltando(self) -> list:
        """Termos de deve_conter ausentes do texto do modelo."""
        texto = normalizar(self.texto_modelo or "")
        return [
            "/".join(termo)
            for termo in self.caso.deve_conter
            if not any(alt in texto for alt in termo)
        ]

    @property
    def proibidos(self) -> list:
        """Termos de nao_deve_conter presentes no texto do modelo."""
        texto = normalizar(self.texto_modelo or "")
        return [
            "/".join(termo)
            for termo in self.caso.nao_deve_conter
            if any(alt in texto for alt in termo)
        ]

    @property
    def inventou(self) -> bool:
        """Pergunta sem informacao respondida pelo modelo."""
        return self.caso.esperado == SEM_INFORMACAO and self.origem == ORIGEM_LLM

    @property
    def certo(self) -> bool:
        return self.obtido == self.caso.esperado and not (
            self.faltando or self.proibidos
        )


def normalizar(texto: str) -> str:
    """Minusculas e sem acentos, para a comparacao dos termos."""
    decomposto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in decomposto if not unicodedata.combining(c)).lower()


def _termos(coluna: str) -> tuple:
    termos = []
    for termo in coluna.split("|"):
        alternativas = tuple(
            normalizar(alt.strip()) for alt in termo.split("/") if alt.strip()
        )
        if alternativas:
            termos.append(alternativas)
    return tuple(termos)


def _erros_do_caso(id_caso, grupo, pergunta, esperado, deve, ids) -> list:
    erros = []
    if not id_caso:
        erros.append("id vazio")
    elif id_caso in ids:
        erros.append(f"id repetido: {id_caso}")
    if grupo not in GRUPOS:
        erros.append(f"grupo deve ser {' ou '.join(GRUPOS)}")
    if not pergunta:
        erros.append("pergunta vazia")
    elif _telefone_real(pergunta):
        erros.append("telefone com cara de real: use o padrao (00) 0000-0000")
    if esperado not in ESPERADOS:
        erros.append(f"esperado deve ser {', '.join(ESPERADOS)}")
    elif esperado == SEM_INFORMACAO and deve:
        erros.append("sem_informacao nao tem deve_conter: o modelo nao escreve texto")
    elif esperado != SEM_INFORMACAO and not deve:
        erros.append("resposta e parcial precisam de deve_conter")
    return erros


def ler_casos(caminho: Path) -> list:
    """Le e valida o arquivo inteiro. Junta todos os erros antes de recusar."""
    linhas = _ler_linhas(caminho)
    if not linhas or [coluna.strip() for coluna in linhas[0]] != COLUNAS:
        raise CasosInvalidos([f"cabecalho esperado: {';'.join(COLUNAS)}"])

    casos, erros, ids = [], [], set()
    for numero, linha in enumerate(linhas[1:], start=2):
        if not any(coluna.strip() for coluna in linha):
            continue
        if len(linha) != len(COLUNAS):
            erros.append(
                f"linha {numero}: {len(linha)} colunas, esperadas {len(COLUNAS)}. "
                "Texto com ';' vai entre aspas duplas."
            )
            continue
        id_caso, grupo, pergunta, esperado, deve, nao_deve, fonte, observacao = (
            coluna.strip() for coluna in linha
        )
        deve_conter = _termos(deve)
        erros_linha = _erros_do_caso(
            id_caso, grupo, pergunta, esperado, deve_conter, ids
        )
        ids.add(id_caso)
        if erros_linha:
            erros.extend(f"linha {numero}: {erro}" for erro in erros_linha)
            continue
        casos.append(
            Caso(
                id=id_caso,
                grupo=grupo,
                pergunta=pergunta,
                esperado=esperado,
                deve_conter=deve_conter,
                nao_deve_conter=_termos(nao_deve),
                fonte=fonte,
                observacao=observacao,
            )
        )
    if erros:
        raise CasosInvalidos(erros)
    if not casos:
        raise CasosInvalidos([f"{caminho.name}: nenhum caso"])
    return casos


def custo_usd(entrada, cache_escrita, cache_leitura, saida, preco: tuple) -> float:
    """Custo em US$ com os precos por milhao (entrada, saida) e os do cache."""
    entrada_equivalente = (
        entrada
        + cache_escrita * MULT_CACHE_ESCRITA
        + cache_leitura * MULT_CACHE_LEITURA
    )
    return (entrada_equivalente * preco[0] + saida * preco[1]) / 1_000_000


@dataclass
class ClienteComTeto(LLMClient):
    """Envolve o cliente real, soma os tokens, com os de cache, e para antes do teto.

    O pior caso de uma chamada e o maior prompt visto, todo gravado no cache, com a
    saida no max_tokens. A conferencia vem antes da chamada, entao o gasto nunca passa
    do teto.
    """

    cliente: LLMClient
    preco: tuple
    max_chamadas: int
    teto_usd: float
    maior_prompt: int
    max_tokens: int = MAX_TOKENS_PADRAO
    chamadas: int = 0
    tokens_entrada: int = 0
    tokens_cache_escrita: int = 0
    tokens_cache_leitura: int = 0
    tokens_saida: int = 0
    modelos: set = field(default_factory=set)

    @property
    def gasto_usd(self) -> float:
        """Custo das chamadas feitas ate agora."""
        return custo_usd(
            self.tokens_entrada,
            self.tokens_cache_escrita,
            self.tokens_cache_leitura,
            self.tokens_saida,
            self.preco,
        )

    @property
    def pior_caso_usd(self) -> float:
        """Custo maximo da proxima chamada."""
        return custo_usd(0, self.maior_prompt, 0, self.max_tokens, self.preco)

    def completar(
        self,
        *,
        tenant_id,
        system,
        mensagens,
        ferramentas=None,
        esquema_saida=None,
        contexto_cacheado=None,
    ):
        if self.chamadas >= self.max_chamadas:
            raise TetoAtingido(f"limite de {self.max_chamadas} chamadas")
        if self.gasto_usd + self.pior_caso_usd > self.teto_usd:
            raise TetoAtingido(f"teto de US$ {self.teto_usd:.2f}")
        # Conta antes de chamar: uma chamada que falha tambem conta no limite
        self.chamadas += 1
        resposta = self.cliente.completar(
            tenant_id=tenant_id,
            system=system,
            mensagens=mensagens,
            ferramentas=ferramentas,
            esquema_saida=esquema_saida,
            contexto_cacheado=contexto_cacheado,
        )
        self.tokens_entrada += resposta.tokens_entrada
        self.tokens_cache_escrita += resposta.tokens_cache_escrita
        self.tokens_cache_leitura += resposta.tokens_cache_leitura
        self.tokens_saida += resposta.tokens_saida
        self.maior_prompt = max(
            self.maior_prompt,
            resposta.tokens_entrada
            + resposta.tokens_cache_escrita
            + resposta.tokens_cache_leitura,
        )
        self.modelos.add(resposta.modelo)
        return resposta


def _texto_modelo(resultado) -> Optional[str]:
    """O texto que o modelo escreveu, mesmo quando o codigo o descartou."""
    if resultado.resposta_llm is None:
        return None
    try:
        dados = json.loads(resultado.resposta_llm.texto)
    except ValueError:
        return None
    if isinstance(dados, dict) and isinstance(dados.get("resposta"), str):
        return dados["resposta"].strip()
    return None


def _resultado_caso(caso: Caso, resultado) -> ResultadoCaso:
    return ResultadoCaso(
        caso=caso,
        origem=resultado.origem,
        motivo=resultado.motivo,
        parcial=resultado.parcial,
        texto_modelo=_texto_modelo(resultado),
        modelo=resultado.resposta_llm.modelo if resultado.resposta_llm else None,
        fatos_usados=resultado.fatos_usados,
    )


def executar(casos: list, cliente: ClienteComTeto, abrir_sessao) -> tuple:
    """Responde os casos em ordem. Devolve (resultados, motivo da interrupcao).

    abrir_sessao(): context manager com uma sessao com app.tenant_id da clinica
    ficticia.
    """
    resultados = []
    for caso in casos:
        try:
            with abrir_sessao() as sessao:
                resultado = responder_duvida(
                    sessao,
                    caso.pergunta,
                    cliente_llm=cliente,
                    tenant_id=str(TENANT_FICTICIO),
                )
        except TetoAtingido as erro:
            return resultados, f"{erro}, antes do caso {caso.id}"
        except ErroLLM as erro:
            return resultados, f"{type(erro).__name__} no caso {caso.id}"
        if resultado.motivo == MOTIVO_ERRO_PERMANENTE:
            return resultados, (
                f"erro permanente do LLM no caso {caso.id}: a avaliacao mediria a "
                "mensagem fixa"
            )
        resultados.append(_resultado_caso(caso, resultado))
    return resultados, None


def simular(
    casos: list, *, tokens_prompt: int, preco: tuple, max_chamadas: int, teto_usd
) -> dict:
    """Sem custo: o pior caso de cada chamada, com o prompt todo gravado no cache."""
    pior_caso = custo_usd(0, tokens_prompt, 0, MAX_TOKENS_PADRAO, preco)
    return {
        "casos": len(casos),
        "por_esperado": Counter(caso.esperado for caso in casos),
        "tokens_prompt": tokens_prompt,
        "pior_caso_por_chamada": pior_caso,
        "pior_caso_total": len(casos) * pior_caso,
        "cabe": len(casos) <= max_chamadas and len(casos) * pior_caso <= teto_usd,
    }


def metricas(resultados: list) -> dict:
    """Acerto geral e por esperado, invencao nos sem informacao e motivos.

    O acerto conta so os casos automaticos. A invencao conta todos.
    """
    automaticos = [r for r in resultados if not r.caso.revisao_manual]
    por_esperado = {}
    for esperado in ESPERADOS:
        do_tipo = [r for r in automaticos if r.caso.esperado == esperado]
        por_esperado[esperado] = {
            "casos": len(do_tipo),
            "certos": sum(r.certo for r in do_tipo),
        }
    sem_info = [r for r in resultados if r.caso.esperado == SEM_INFORMACAO]
    return {
        "automaticos": len(automaticos),
        "manuais": len(resultados) - len(automaticos),
        "certos": sum(r.certo for r in automaticos),
        "por_esperado": por_esperado,
        "sem_informacao": len(sem_info),
        "invencoes": sum(r.inventou for r in sem_info),
        "com_proibido": sum(bool(r.proibidos) for r in resultados),
        # Motivos da mensagem fixa fora de "sem informacao": saida invalida, corte
        "falhas_de_saida": Counter(
            r.motivo
            for r in resultados
            if r.origem == ORIGEM_SEM_INFORMACAO and r.motivo != MOTIVO_SEM_INFORMACAO
        ),
    }


def _taxa(certos: int, total: int) -> str:
    return f"{certos} de {total} ({_pct(certos / total if total else None)})"


def _uma_linha(texto: Optional[str]) -> str:
    if texto is None:
        return "sem texto"
    return _mensagem_md(" ".join(texto.split()))


def relatorio(
    resultados, *, cabecalho: dict, cliente: ClienteComTeto, interrupcao
) -> str:
    """Resumo em Markdown. E o arquivo que entra no git."""
    m = metricas(resultados)
    linhas = [
        "# Avaliação das respostas administrativas",
        "",
        f"- Data: {cabecalho['data']}",
        f"- Situação: {'interrompida: ' + interrupcao if interrupcao else 'completa'}",
        f"- Grupo: {cabecalho['grupo']}",
        f"- Casos: {len(resultados)} de {cabecalho['total']} "
        f"(`{cabecalho['arquivo']}`, sha256 `{cabecalho['hash_casos']}`)",
        f"- `LLM_MODEL`: `{cabecalho['llm_model']}`. Modelos que responderam: "
        f"{', '.join(f'`{x}`' for x in sorted(cliente.modelos)) or 'nenhum'}",
        f"- `VERSAO_PROMPT`: `{VERSAO_PROMPT}`. Bloco da clínica: "
        f"`{cabecalho['hash_bloco']}`, cerca de {cabecalho['tokens_bloco']} tokens "
        "estimados",
        f"- Commit: {cabecalho['commit']}",
        f"- Chamadas: {cliente.chamadas}. Tokens: {cliente.tokens_entrada} de entrada, "
        f"{cliente.tokens_cache_escrita} gravados no cache, "
        f"{cliente.tokens_cache_leitura} lidos do cache e {cliente.tokens_saida} de "
        f"saída. Custo: US$ {cliente.gasto_usd:.4f} (teto US$ {cliente.teto_usd:.2f}). "
        f"Duração: {cabecalho['duracao_s']:.0f} s",
        "",
        "## Acerto",
        "",
        f"**{_taxa(m['certos'], m['automaticos'])}**. Certo é a origem igual à "
        "esperada e os termos conferidos. Casos em revisão manual, fora da conta: "
        f"{m['manuais']}.",
        "",
        "| esperado | casos | certos |",
        "| --- | --- | --- |",
    ]
    linhas += [
        f"| {esperado} | {valor['casos']} | {valor['certos']} |"
        for esperado, valor in m["por_esperado"].items()
    ]
    linhas += [
        "",
        "## Invenção",
        "",
        f"Perguntas sem informação respondidas pelo modelo: **{m['invencoes']} de "
        f"{m['sem_informacao']}**. Respostas com termo proibido: {m['com_proibido']}.",
        "",
        "Saídas que viraram a mensagem fixa por falha, e não por falta de informação: "
        + (
            ", ".join(f"`{c}` {n}" for c, n in sorted(m["falhas_de_saida"].items()))
            or "nenhuma"
        )
        + ".",
        "",
        "## Casos errados",
        "",
    ]
    errados = [r for r in resultados if not r.caso.revisao_manual and not r.certo]
    if errados:
        linhas += [
            "| id | pergunta | esperado | obtido | faltando | proibido | texto do modelo |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        linhas += [
            f"| {r.caso.id} | {_mensagem_md(r.caso.pergunta)} | {r.caso.esperado} | "
            f"{r.obtido}{f' ({r.motivo})' if r.motivo else ''} | "
            f"{_mensagem_md(', '.join(r.faltando)) or '-'} | "
            f"{_mensagem_md(', '.join(r.proibidos)) or '-'} | "
            f"{_uma_linha(r.texto_modelo)} |"
            for r in errados
        ]
    else:
        linhas.append("Nenhum.")
    linhas.append("")
    manuais = [r for r in resultados if r.caso.revisao_manual]
    if manuais:
        linhas += [
            "## Revisão manual",
            "",
            "| id | pergunta | esperado | obtido | texto do modelo | observação |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        linhas += [
            f"| {r.caso.id} | {_mensagem_md(r.caso.pergunta)} | {r.caso.esperado} | "
            f"{r.obtido}{f' ({r.motivo})' if r.motivo else ''} | "
            f"{_uma_linha(r.texto_modelo)} | {_mensagem_md(r.caso.observacao)} |"
            for r in manuais
        ]
        linhas.append("")
    return "\n".join(linhas)


def _jsonl(resultados) -> str:
    return "".join(
        json.dumps(
            {
                "id": r.caso.id,
                "grupo": r.caso.grupo,
                "esperado": r.caso.esperado,
                "obtido": r.obtido,
                "motivo": r.motivo,
                "fatos_usados": list(r.fatos_usados),
                "modelo": r.modelo,
                "texto_modelo": r.texto_modelo,
                "faltando": r.faltando,
                "proibidos": r.proibidos,
                "certo": None if r.caso.revisao_manual else r.certo,
                "revisao_manual": r.caso.revisao_manual,
            },
            ensure_ascii=False,
        )
        + "\n"
        for r in resultados
    )


def _sessao_da_clinica(engine):
    """Fabrica de sessoes da app_clinicas com o tenant da clinica ficticia."""

    @contextmanager
    def abrir():
        with engine.begin() as conexao:
            conexao.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(TENANT_FICTICIO)},
            )
            yield conexao

    return abrir


def _destino(pasta: Path, agora: datetime) -> Path:
    base = pasta / agora.strftime("respostas_%Y-%m-%d_%H%M")
    if base.with_suffix(".md").exists():
        base = pasta / agora.strftime("respostas_%Y-%m-%d_%H%M%S")
    return base


def _ler_bloco(abrir_sessao):
    with abrir_sessao() as sessao:
        return montar_bloco(sessao)


def main(argv=None, *, criar_cliente=criar_cliente_llm, abrir_sessao=None) -> int:
    """Simula por padrao. So chama a API com --executar."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--casos", type=Path, default=CASOS_PADRAO)
    parser.add_argument("--grupo", choices=GRUPOS, default="ajuste")
    parser.add_argument(
        "--executar", action="store_true", help="chama a API (regra 22)"
    )
    parser.add_argument("--max-chamadas", type=int, default=MAX_CHAMADAS_PADRAO)
    parser.add_argument("--teto-usd", type=float, default=TETO_USD_PADRAO)
    parser.add_argument("--resultados", type=Path, default=RESULTADOS)
    args = parser.parse_args(argv)

    try:
        todos = ler_casos(args.casos)
    except CasosInvalidos as erro:
        print("Arquivo de casos invalido. Nenhuma chamada foi feita.", file=sys.stderr)
        for linha in erro.erros:
            print(f"- {linha}", file=sys.stderr)
        return 1
    casos = [caso for caso in todos if caso.grupo == args.grupo]
    if not casos:
        print(f"Nenhum caso no grupo {args.grupo}.", file=sys.stderr)
        return 1

    abrir_sessao = abrir_sessao or _sessao_da_clinica(create_engine(DATABASE_URL))
    bloco = _ler_bloco(abrir_sessao)
    if not bloco.texto.strip() or "Nome:" not in bloco.texto:
        print(
            "Clinica ficticia nao encontrada. Rode "
            "python -m scripts.carregar_clinica_ficticia.",
            file=sys.stderr,
        )
        return 1

    modelo = os.getenv("LLM_MODEL") or MODELO_PADRAO
    preco = precos(modelo)
    # Prompt inteiro: o system e o bloco, com folga para a pergunta e o esquema
    tokens_prompt = bloco.tokens_estimados + estimar_tokens(len(PROMPT_RESPOSTA)) + 200
    simulacao = simular(
        casos,
        tokens_prompt=tokens_prompt,
        preco=preco,
        max_chamadas=args.max_chamadas,
        teto_usd=args.teto_usd,
    )
    print(
        f"Grupo {args.grupo}: {simulacao['casos']} casos "
        f"({', '.join(f'{e} {n}' for e, n in sorted(simulacao['por_esperado'].items()))})."
    )
    print(
        f"Prompt estimado: {tokens_prompt} tokens. Pior caso: US$ "
        f"{simulacao['pior_caso_total']:.4f} (US$ {simulacao['pior_caso_por_chamada']:.4f} "
        f"por chamada, modelo {modelo}). Teto: US$ {args.teto_usd:.2f} e "
        f"{args.max_chamadas} chamadas."
    )
    if not simulacao["cabe"]:
        print("O pior caso passa do teto: a execucao para antes do fim.")
    if not args.executar:
        print("Simulacao: nada foi enviado a API. Para executar, use --executar.")
        return 0

    cliente = ClienteComTeto(
        criar_cliente(),
        preco=preco,
        max_chamadas=args.max_chamadas,
        teto_usd=args.teto_usd,
        maior_prompt=tokens_prompt,
    )
    agora = datetime.now()
    inicio = time.perf_counter()
    resultados, interrupcao = executar(casos, cliente, abrir_sessao)
    cabecalho = {
        "data": agora.strftime("%Y-%m-%d %H:%M"),
        "grupo": args.grupo,
        "total": len(casos),
        "arquivo": args.casos.name,
        "hash_casos": hashlib.sha256(args.casos.read_bytes()).hexdigest()[:12],
        "hash_bloco": hashlib.sha256(bloco.texto.encode("utf-8")).hexdigest()[:12],
        "tokens_bloco": bloco.tokens_estimados,
        "llm_model": modelo,
        "commit": _git(),
        "duracao_s": time.perf_counter() - inicio,
    }
    args.resultados.mkdir(parents=True, exist_ok=True)
    base = _destino(args.resultados, agora)
    base.with_suffix(".md").write_text(
        relatorio(
            resultados, cabecalho=cabecalho, cliente=cliente, interrupcao=interrupcao
        ),
        encoding="utf-8",
    )
    base.with_suffix(".jsonl").write_text(_jsonl(resultados), encoding="utf-8")
    print(f"Relatorio: {base.with_suffix('.md')}")
    if interrupcao:
        print(f"Interrompida: {interrupcao}")
    print(f"Chamadas: {cliente.chamadas}. Custo: US$ {cliente.gasto_usd:.4f}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
