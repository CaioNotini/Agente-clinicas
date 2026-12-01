"""Avaliacao do classificador da etapa 7 contra casos rotulados (semente da etapa 10).

Uso, na raiz do projeto:

    python -m eval.avaliar_classificacao              # simulacao, sem custo
    python -m eval.avaliar_classificacao --executar   # chama a API (regra 22)

Arquivo de casos: eval/casos_classificacao.csv, em UTF-8 e separado por ";", lido
com o modulo csv. Uma mensagem com ";" vai entre aspas duplas, como o Excel grava.
Colunas:

    id;mensagem;esperado;subtipo;fonte;observacao

- esperado: as categorias da decisao esperada, separadas por "+" e em qualquer
  ordem. Vazio significa ambiguo. A comparacao e com a decisao, depois dos limites
  e da prioridade (decidir). Com urgencia, a decisao so tem urgencia (ADR 0012),
  entao urgencia vai sozinha. Sem urgencia, a decisao tem todas as aceitas.
- subtipo: pergunta ou sintoma, so quando esperado tem clinico_bloqueado. Vazio nao
  avalia o subtipo.
- fonte e observacao sao livres.

Sem --executar, o script so valida o arquivo, roda a regra localmente e mostra
quantos casos iriam ao LLM e o custo maximo. Nenhum cliente LLM e criado.

Com --executar, cada caso passa pelo classificador real (classificar_com_caminho,
aplicar_limites e decidir), com o cliente da fabrica, criado a partir das variaveis de
ambiente. Antes de cada chamada, o script confere se o pior caso dela cabe no teto
de custo e no limite de chamadas. Se nao couber, para e marca o relatorio como
interrompido. Um erro do LLM tambem para a execucao: com erro permanente, a
avaliacao mediria a regra, e nao o LLM.

O script so le o prompt, os limites e a regra. Nunca os altera. Ajustes com base no
resultado sao da etapa 10.

Saidas em eval/resultados/: AAAA-MM-DD_HHMM.md, o resumo que entra no git, e
AAAA-MM-DD_HHMM.jsonl, com cada caso e as confiancas brutas, fora do git.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.classification.classificador import (
    CAMINHO_LLM,
    CAMINHO_REGRA_ERRO_LLM,
    classificar_com_caminho,
)
from app.classification.llm import VERSAO_PROMPT
from app.classification.regra import VERSAO_REGRA, classificar_por_regra
from app.classification.resultado import (
    AMBIGUO,
    CATEGORIAS_INTENCAO,
    CLINICO_BLOQUEADO,
    LIMITES,
    SUBTIPOS,
    URGENCIA,
    aplicar_limites,
    decidir,
)
from app.config import MAX_TOKENS_PADRAO
from app.llm.base import LLMClient
from app.llm.erros import ErroLLM
from app.llm.fabrica import criar_cliente_llm

PASTA = Path(__file__).resolve().parent
CASOS_PADRAO = PASTA / "casos_classificacao.csv"
RESULTADOS = PASTA / "resultados"

COLUNAS = ["id", "mensagem", "esperado", "subtipo", "fonte", "observacao"]
# Ordem das linhas do relatorio. ambiguo entra como rotulo do conjunto vazio.
ROTULOS = ("urgencia", "clinico_bloqueado", "administrativo", "agendamento", AMBIGUO)

MAX_CHAMADAS_PADRAO = 200
TETO_USD_PADRAO = 1.00
MODELO_PADRAO = "claude-haiku-5-5"
# US$ por milhao de tokens (entrada, saida). Os tokens de raciocinio contam como
# saida. Conferir na pagina de precos antes de executar. Um modelo fora da tabela
# nao executa, porque o teto deixaria de valer.
PRECOS_USD_POR_MILHAO = {"claude-haiku-5-5": (0.10, 0.50)}
# Entrada estimada da primeira chamada, com folga sobre o prompt e o esquema. Depois
# vale a maior entrada medida.
TOKENS_ENTRADA_ESTIMADOS = 2000
TENANT_FICTICIO = "11111111-1111-1111-1111-111111111111"

# Sequencia com cara de telefone. So passa o DDD 00, que nao existe.
_PARECE_TELEFONE = re.compile(r"\d[\d\s().-]{6,}\d")
_DIGITOS_MINIMOS_TELEFONE = 8


class CasosInvalidos(Exception):
    """O arquivo de casos tem erros. Nenhuma chamada e feita."""

    def __init__(self, erros):
        super().__init__("\n".join(erros))
        self.erros = erros


class TetoAtingido(Exception):
    """A proxima chamada passaria do limite de chamadas ou do teto de custo."""


@dataclass(frozen=True)
class Caso:
    """Uma linha do arquivo de casos."""

    id: str
    mensagem: str
    esperado: frozenset
    subtipo: Optional[str]
    fonte: str
    observacao: str


@dataclass(frozen=True)
class ResultadoCaso:
    """O que o classificador fez com um caso."""

    caso: Caso
    caminho: str
    modelo: Optional[str]
    # Intencoes brutas, com a confianca, e as categorias da decisao
    intencoes: tuple
    decididas: frozenset
    subtipo_decidido: Optional[str]

    @property
    def certo(self) -> bool:
        """Decisao igual a esperada e, quando o caso tem subtipo, subtipo igual."""
        if self.decididas != self.caso.esperado:
            return False
        return self.caso.subtipo is None or self.subtipo_decidido == self.caso.subtipo


def _telefone_real(mensagem: str) -> bool:
    for trecho in _PARECE_TELEFONE.findall(mensagem):
        digitos = re.sub(r"\D", "", trecho)
        if len(digitos) >= _DIGITOS_MINIMOS_TELEFONE and not digitos.startswith("00"):
            return True
    return False


def _ler_linhas(caminho: Path) -> list:
    try:
        texto = caminho.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CasosInvalidos(
            [f"{caminho.name}: o arquivo nao esta em UTF-8. Salve como CSV UTF-8."]
        ) from exc
    return list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))


def _erros_do_caso(id_caso, mensagem, categorias, subtipo, ids) -> list:
    erros = []
    if not id_caso:
        erros.append("id vazio")
    elif id_caso in ids:
        erros.append(f"id repetido: {id_caso}")
    if not mensagem:
        erros.append("mensagem vazia")
    elif _telefone_real(mensagem):
        erros.append("telefone com cara de real: use o padrao (00) 0000-0000")
    desconhecidas = [c for c in categorias if c not in CATEGORIAS_INTENCAO]
    if desconhecidas:
        erros.append(f"categoria desconhecida: {', '.join(desconhecidas)}")
    if len(categorias) != len(set(categorias)):
        erros.append("categoria repetida em esperado")
    if URGENCIA in categorias and len(categorias) > 1:
        erros.append("com urgencia, a decisao so tem urgencia: use urgencia sozinha")
    if subtipo and subtipo not in SUBTIPOS:
        erros.append(f"subtipo desconhecido: {subtipo}")
    if subtipo and CLINICO_BLOQUEADO not in categorias:
        erros.append("subtipo so com clinico_bloqueado em esperado")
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
                "Mensagem com ';' vai entre aspas duplas."
            )
            continue
        id_caso, mensagem, esperado, subtipo, fonte, observacao = (
            coluna.strip() for coluna in linha
        )
        categorias = (
            [parte.strip() for parte in esperado.split("+")] if esperado else []
        )
        erros_linha = _erros_do_caso(id_caso, mensagem, categorias, subtipo, ids)
        ids.add(id_caso)
        if erros_linha:
            erros.extend(f"linha {numero}: {erro}" for erro in erros_linha)
            continue
        casos.append(
            Caso(
                id=id_caso,
                mensagem=mensagem,
                esperado=frozenset(categorias),
                subtipo=subtipo or None,
                fonte=fonte,
                observacao=observacao,
            )
        )
    if erros:
        raise CasosInvalidos(erros)
    if not casos:
        raise CasosInvalidos([f"{caminho.name}: nenhum caso"])
    return casos


def precos(modelo: str) -> tuple:
    """Precos do modelo. Sem preco, nem simula nem executa: o teto deixaria de valer."""
    if modelo not in PRECOS_USD_POR_MILHAO:
        raise SystemExit(
            f"sem preco para o modelo {modelo!r}. Acrescente em PRECOS_USD_POR_MILHAO, "
            "conferido na pagina de precos, para o teto de custo valer."
        )
    return PRECOS_USD_POR_MILHAO[modelo]


def custo_usd(tokens_entrada: int, tokens_saida: int, preco: tuple) -> float:
    """Custo em US$ com os precos por milhao de tokens (entrada, saida)."""
    return (tokens_entrada * preco[0] + tokens_saida * preco[1]) / 1_000_000


@dataclass
class ClienteComTeto(LLMClient):
    """Envolve o cliente real, soma os tokens e para antes de passar dos limites.

    O pior caso de uma chamada e a maior entrada vista com a saida no max_tokens.
    A conferencia vem antes da chamada, entao o gasto nunca passa do teto.
    """

    cliente: LLMClient
    preco: tuple
    max_chamadas: int
    teto_usd: float
    max_tokens: int = MAX_TOKENS_PADRAO
    chamadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    maior_entrada: int = TOKENS_ENTRADA_ESTIMADOS
    modelos: set = field(default_factory=set)

    @property
    def gasto_usd(self) -> float:
        """Custo das chamadas feitas ate agora."""
        return custo_usd(self.tokens_entrada, self.tokens_saida, self.preco)

    @property
    def pior_caso_usd(self) -> float:
        """Custo maximo da proxima chamada."""
        return custo_usd(self.maior_entrada, self.max_tokens, self.preco)

    def completar(
        self, *, tenant_id, system, mensagens, ferramentas=None, esquema_saida=None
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
        )
        self.tokens_entrada += resposta.tokens_entrada
        self.tokens_saida += resposta.tokens_saida
        self.maior_entrada = max(self.maior_entrada, resposta.tokens_entrada)
        self.modelos.add(resposta.modelo)
        return resposta


def _resultado_caso(caso: Caso, classificacao) -> ResultadoCaso:
    decisao = decidir(aplicar_limites(classificacao.resultado))
    subtipo = next(
        (i.subtipo for i in decisao.itens if i.categoria == CLINICO_BLOQUEADO), None
    )
    return ResultadoCaso(
        caso=caso,
        caminho=classificacao.caminho,
        modelo=classificacao.modelo,
        intencoes=classificacao.resultado.intencoes,
        decididas=frozenset(i.categoria for i in decisao.itens),
        subtipo_decidido=subtipo,
    )


def executar(casos: list, cliente: ClienteComTeto) -> tuple:
    """Classifica os casos em ordem. Devolve (resultados, motivo da interrupcao)."""
    resultados = []
    for caso in casos:
        try:
            classificacao = classificar_com_caminho(
                caso.mensagem, cliente_llm=cliente, tenant_id=TENANT_FICTICIO
            )
        except TetoAtingido as erro:
            return resultados, f"{erro}, antes do caso {caso.id}"
        except ErroLLM as erro:
            return resultados, f"{type(erro).__name__} no caso {caso.id}"
        if classificacao.caminho == CAMINHO_REGRA_ERRO_LLM:
            return resultados, (
                f"erro permanente do LLM no caso {caso.id}: a avaliacao mediria a regra"
            )
        resultados.append(_resultado_caso(caso, classificacao))
    return resultados, None


def simular(casos: list, *, preco: tuple, max_chamadas: int, teto_usd: float) -> dict:
    """Sem custo: roda so a regra para saber quais casos iriam ao LLM."""
    pela_regra = [
        caso
        for caso in casos
        if any(
            i.categoria == URGENCIA
            for i in classificar_por_regra(caso.mensagem).intencoes
        )
    ]
    ao_llm = len(casos) - len(pela_regra)
    pior_caso = custo_usd(TOKENS_ENTRADA_ESTIMADOS, MAX_TOKENS_PADRAO, preco)
    ids_pela_regra = {caso.id for caso in pela_regra}
    return {
        "casos": len(casos),
        "urgencia_pela_regra": len(pela_regra),
        "ao_llm": ao_llm,
        "pior_caso_por_chamada": pior_caso,
        "pior_caso_total": ao_llm * pior_caso,
        "cabe": ao_llm <= max_chamadas and ao_llm * pior_caso <= teto_usd,
        # Com human_mode, so a regra classifica: estas urgencias passariam
        "urgencias_fora_da_regra": [
            caso.id
            for caso in casos
            if URGENCIA in caso.esperado and caso.id not in ids_pela_regra
        ],
    }


def metricas(resultados: list) -> dict:
    """Acertos, precisao e recall por rotulo. O conjunto vazio conta como ambiguo."""
    por_rotulo = {}
    for rotulo in ROTULOS:
        vp = fp = fn = 0
        for r in resultados:
            esperado = r.caso.esperado or {AMBIGUO}
            decidido = r.decididas or {AMBIGUO}
            vp += rotulo in esperado and rotulo in decidido
            fp += rotulo not in esperado and rotulo in decidido
            fn += rotulo in esperado and rotulo not in decidido
        por_rotulo[rotulo] = {
            "esperados": vp + fn,
            "acertos": vp,
            "falsos_positivos": fp,
            "precisao": vp / (vp + fp) if vp + fp else None,
            "recall": vp / (vp + fn) if vp + fn else None,
        }
    com_subtipo = [
        r
        for r in resultados
        if r.caso.subtipo is not None and CLINICO_BLOQUEADO in r.decididas
    ]
    return {
        "por_rotulo": por_rotulo,
        "exatos": sum(r.decididas == r.caso.esperado for r in resultados),
        "subtipo_avaliados": len(com_subtipo),
        "subtipo_certos": sum(
            r.subtipo_decidido == r.caso.subtipo for r in com_subtipo
        ),
        "caminhos": Counter(r.caminho for r in resultados),
    }


def _pct(valor: Optional[float]) -> str:
    return "sem casos" if valor is None else f"{valor:.0%}"


def _categorias(conjunto) -> str:
    return "+".join(sorted(conjunto)) if conjunto else AMBIGUO


def _brutas(intencoes) -> str:
    return (
        ", ".join(
            f"{i.categoria}{'/' + i.subtipo if i.subtipo else ''}"
            f"{'' if i.confianca is None else f' {i.confianca:.2f}'}"
            for i in intencoes
        )
        or "nenhuma"
    )


def _mensagem_md(texto: str) -> str:
    return texto.replace("|", "\\|")


def _git() -> str:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=PASTA,
        ).stdout.strip()
        sujo = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
            cwd=PASTA,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "desconhecido"
    return f"{commit}, com mudancas locais" if sujo else commit


def relatorio(
    resultados, *, cabecalho: dict, cliente: ClienteComTeto, interrupcao
) -> str:
    """Resumo em Markdown. E o arquivo que entra no git."""
    m = metricas(resultados)
    urgencia = m["por_rotulo"][URGENCIA]
    linhas = [
        "# Avaliação da classificação",
        "",
        f"- Data: {cabecalho['data']}",
        f"- Situação: {'interrompida: ' + interrupcao if interrupcao else 'completa'}",
        f"- Casos: {len(resultados)} de {cabecalho['total']} "
        f"(`{cabecalho['arquivo']}`, sha256 `{cabecalho['hash_casos']}`)",
        f"- `LLM_MODEL`: `{cabecalho['llm_model']}`. Modelos que responderam: "
        f"{', '.join(f'`{x}`' for x in sorted(cliente.modelos)) or 'nenhum'}",
        f"- `VERSAO_PROMPT`: `{VERSAO_PROMPT}`. `VERSAO_REGRA`: `{VERSAO_REGRA}`",
        "- Limites: " + ", ".join(f"`{c}` {v}" for c, v in sorted(LIMITES.items())),
        f"- Commit: {cabecalho['commit']}",
        f"- Chamadas: {cliente.chamadas}. Tokens: {cliente.tokens_entrada} de entrada e "
        f"{cliente.tokens_saida} de saída. Custo: US$ {cliente.gasto_usd:.4f} "
        f"(teto US$ {cliente.teto_usd:.2f}). Duração: {cabecalho['duracao_s']:.0f} s",
        "",
        "## Recall de urgência",
        "",
        f"**{_pct(urgencia['recall'])}** ({urgencia['acertos']} de {urgencia['esperados']}).",
        "",
    ]
    perdidas = [
        r
        for r in resultados
        if URGENCIA in r.caso.esperado and URGENCIA not in r.decididas
    ]
    if perdidas:
        linhas += [
            "Urgências não detectadas:",
            "",
            "| id | mensagem | decisão | caminho |",
            "| --- | --- | --- | --- |",
        ]
        linhas += [
            f"| {r.caso.id} | {_mensagem_md(r.caso.mensagem)} | "
            f"{_categorias(r.decididas)} | {r.caminho} |"
            for r in perdidas
        ]
        linhas.append("")

    linhas += [
        "## Urgências detectadas só pelo LLM",
        "",
        "Com `human_mode` ativo, só a regra classifica "
        "([ADR 0012](../../docs/decisions/0012-saida-da-classificacao.md)). "
        "Estas urgências não seriam detectadas numa conversa assumida. As rotuladas como "
        "urgência são candidatas à regra na etapa 10.",
        "",
    ]
    so_llm = [
        r for r in resultados if URGENCIA in r.decididas and r.caminho == CAMINHO_LLM
    ]
    if so_llm:
        linhas += ["| id | mensagem | rotulada como urgência |", "| --- | --- | --- |"]
        linhas += [
            f"| {r.caso.id} | {_mensagem_md(r.caso.mensagem)} | "
            f"{'sim' if URGENCIA in r.caso.esperado else 'não'} |"
            for r in so_llm
        ]
    else:
        linhas.append("Nenhuma.")
    linhas.append("")

    linhas += [
        "## Por intenção",
        "",
        f"Exatos: {m['exatos']} de {len(resultados)}. A comparação é entre as categorias "
        "esperadas e as da decisão, depois dos limites e da prioridade.",
        "",
        "| intenção | esperados | acertos | falsos positivos | precisão | recall |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for rotulo, valor in m["por_rotulo"].items():
        linhas.append(
            f"| {rotulo} | {valor['esperados']} | {valor['acertos']} | "
            f"{valor['falsos_positivos']} | {_pct(valor['precisao'])} | {_pct(valor['recall'])} |"
        )
    linhas += [
        "",
        f"Subtipo do clínico: {m['subtipo_certos']} certos de {m['subtipo_avaliados']} avaliados.",
        "",
        "Caminhos: "
        + (
            ", ".join(f"`{c}` {n}" for c, n in sorted(m["caminhos"].items()))
            or "nenhum"
        ),
        "",
        "## Casos errados",
        "",
    ]
    errados = [r for r in resultados if not r.certo]
    if errados:
        linhas += [
            "| id | mensagem | esperado | decisão | intenções brutas | caminho |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in errados:
            esperado = _categorias(r.caso.esperado) + (
                f"/{r.caso.subtipo}" if r.caso.subtipo else ""
            )
            decisao = _categorias(r.decididas) + (
                f"/{r.subtipo_decidido}" if r.subtipo_decidido else ""
            )
            linhas.append(
                f"| {r.caso.id} | {_mensagem_md(r.caso.mensagem)} | {esperado} | {decisao} | "
                f"{_brutas(r.intencoes)} | {r.caminho} |"
            )
    else:
        linhas.append("Nenhum.")
    linhas.append("")
    return "\n".join(linhas)


def _jsonl(resultados) -> str:
    return "".join(
        json.dumps(
            {
                "id": r.caso.id,
                "esperado": sorted(r.caso.esperado),
                "subtipo_esperado": r.caso.subtipo,
                "caminho": r.caminho,
                "modelo": r.modelo,
                "intencoes": [
                    {
                        "categoria": i.categoria,
                        "subtipo": i.subtipo,
                        "confianca": i.confianca,
                    }
                    for i in r.intencoes
                ],
                "decididas": sorted(r.decididas),
                "certo": r.certo,
            },
            ensure_ascii=False,
        )
        + "\n"
        for r in resultados
    )


def _destino(pasta: Path, agora: datetime) -> Path:
    base = pasta / agora.strftime("%Y-%m-%d_%H%M")
    if base.with_suffix(".md").exists():
        base = pasta / agora.strftime("%Y-%m-%d_%H%M%S")
    return base


def _mostrar_simulacao(simulacao: dict, modelo: str, args) -> None:
    print(
        f"Casos: {simulacao['casos']}. "
        f"Urgencia pela regra, sem LLM: {simulacao['urgencia_pela_regra']}."
    )
    print(
        f"Ao LLM: {simulacao['ao_llm']}. Pior caso: US$ {simulacao['pior_caso_total']:.4f} "
        f"(US$ {simulacao['pior_caso_por_chamada']:.4f} por chamada, modelo {modelo}). "
        f"Teto: US$ {args.teto_usd:.2f} e {args.max_chamadas} chamadas."
    )
    if not simulacao["cabe"]:
        print("O pior caso passa do teto: a execucao para antes do fim.")
    if simulacao["urgencias_fora_da_regra"]:
        print(
            "Urgencias esperadas que a regra nao pega (com human_mode, nao seriam "
            f"detectadas): {', '.join(simulacao['urgencias_fora_da_regra'])}"
        )


def main(argv=None, *, criar_cliente=criar_cliente_llm) -> int:
    """Simula por padrao. So chama a API com --executar."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--casos", type=Path, default=CASOS_PADRAO)
    parser.add_argument(
        "--executar", action="store_true", help="chama a API (regra 22)"
    )
    parser.add_argument("--max-chamadas", type=int, default=MAX_CHAMADAS_PADRAO)
    parser.add_argument("--teto-usd", type=float, default=TETO_USD_PADRAO)
    parser.add_argument("--resultados", type=Path, default=RESULTADOS)
    args = parser.parse_args(argv)

    try:
        casos = ler_casos(args.casos)
    except CasosInvalidos as erro:
        print("Arquivo de casos invalido. Nenhuma chamada foi feita.", file=sys.stderr)
        for linha in erro.erros:
            print(f"- {linha}", file=sys.stderr)
        return 1

    modelo = os.getenv("LLM_MODEL") or MODELO_PADRAO
    preco = precos(modelo)
    simulacao = simular(
        casos, preco=preco, max_chamadas=args.max_chamadas, teto_usd=args.teto_usd
    )
    _mostrar_simulacao(simulacao, modelo, args)
    if not args.executar:
        print("Simulacao: nada foi enviado a API. Para executar, use --executar.")
        return 0

    cliente = ClienteComTeto(
        criar_cliente(),
        preco=preco,
        max_chamadas=args.max_chamadas,
        teto_usd=args.teto_usd,
    )
    agora = datetime.now()
    inicio = time.perf_counter()
    resultados, interrupcao = executar(casos, cliente)
    cabecalho = {
        "data": agora.strftime("%Y-%m-%d %H:%M"),
        "total": len(casos),
        "arquivo": args.casos.name,
        "hash_casos": hashlib.sha256(args.casos.read_bytes()).hexdigest()[:12],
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
