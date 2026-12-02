"""Confere que a divisao de um documento em varios nao perdeu nem acrescentou texto.

Uso:
    python scripts/conferir_divisao.py COMMIT ARQUIVO_ANTIGO NOVO... [--secao-nova TITULO]

Le ARQUIVO_ANTIGO como estava em COMMIT (git show) e compara com os arquivos NOVOS,
incluindo o indice que ficou no lugar do antigo. Ignora o cabecalho Papel/Entrada/
Relaciona-se com dos dois lados e normaliza os links: um link e comparado pelo destino
resolvido, entao "./decisions/x.md" no antigo e "../decisions/x.md" num arquivo de uma
subpasta valem o mesmo, e "#ancora" no antigo vale o mesmo que "./outro.md#ancora" quando
outro.md e um dos arquivos novos. --secao-nova exclui dos novos uma secao inteira que e
texto novo permitido (por exemplo o mapa do indice). Pode ser repetido.

Linhas em branco nao contam. Confere que:
- toda linha do antigo aparece nos novos o mesmo numero de vezes, e vice-versa
- dentro de cada arquivo novo, as linhas estao na mesma ordem do antigo

Sai com 1 se houver diferenca. Uso unico por fase de divisao, apagado na fase 7 do plano.
So usa a biblioteca padrao.
"""

import argparse
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

RE_LINK = re.compile(r"\]\(\s*([^)\s]+)\s*\)")
RE_ESQUEMA = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
RE_TITULO = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
CAMPOS = ("Papel:", "Entrada:", "Relaciona-se com:")


def sem_cabecalho(linhas: list[str]) -> list[str]:
    """Tira o cabecalho do topo, em bloco de codigo ou em linhas soltas."""
    if linhas and linhas[0].strip() == "```":
        fim = next((i for i in range(1, len(linhas)) if linhas[i].strip() == "```"), None)
        if fim is not None and any(l.startswith(CAMPOS[0]) for l in linhas[1:fim]):
            return linhas[fim + 1 :]
    i = 0
    while i < len(linhas) and linhas[i].startswith(CAMPOS):
        i += 1
    return linhas[i:]


def sem_secoes(linhas: list[str], titulos: list[str]) -> list[str]:
    """Remove as secoes cujo titulo esta em titulos, ate o proximo titulo de nivel igual ou maior."""
    saida, nivel_cortado = [], None
    for linha in linhas:
        titulo = RE_TITULO.match(linha)
        if titulo:
            nivel = len(titulo.group(1))
            if nivel_cortado is not None and nivel <= nivel_cortado:
                nivel_cortado = None
            if nivel_cortado is None and titulo.group(2) in titulos:
                nivel_cortado = nivel
        if nivel_cortado is None:
            saida.append(linha)
    return saida


def normalizar(linha: str, arquivo: str, antigo: str, novos: set[str]) -> str:
    """Troca cada link pelo destino resolvido. Link para um arquivo novo conta como o antigo."""

    def trocar(achado):
        alvo = achado.group(1)
        if RE_ESQUEMA.match(alvo):
            return achado.group(0)
        caminho, _, ancora = alvo.partition("#")
        if caminho:
            destino = os.path.normpath(os.path.join(os.path.dirname(arquivo), caminho))
        else:
            destino = os.path.normpath(arquivo)
        destino = destino.replace("\\", "/")
        if destino in novos:
            destino = antigo
        return f"]({destino}#{ancora})" if ancora else f"]({destino})"

    return RE_LINK.sub(trocar, linha)


def conteudo(linhas: list[str], arquivo: str, antigo: str, novos: set[str]) -> list[str]:
    return [normalizar(l, arquivo, antigo, novos) for l in linhas if l.strip()]


def subsequencia(parte: list[str], todo: list[str]) -> int | None:
    """Indice da primeira linha de parte fora de ordem em relacao a todo, ou None."""
    pos = 0
    for i, linha in enumerate(parte):
        try:
            pos = todo.index(linha, pos) + 1
        except ValueError:
            return i
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("commit")
    parser.add_argument("antigo")
    parser.add_argument("novos", nargs="+")
    parser.add_argument("--secao-nova", action="append", default=[])
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    antigo = os.path.normpath(args.antigo).replace("\\", "/")
    novos_norm = {os.path.normpath(n).replace("\\", "/") for n in args.novos}
    texto_antigo = subprocess.run(
        ["git", "show", f"{args.commit}:{antigo}"],
        capture_output=True, check=True, encoding="utf-8",
    ).stdout
    base = conteudo(sem_cabecalho(texto_antigo.splitlines()), antigo, antigo, novos_norm)

    todos_novos, fora_de_ordem = [], []
    for novo in args.novos:
        nome = os.path.normpath(novo).replace("\\", "/")
        linhas = Path(novo).read_text(encoding="utf-8").splitlines()
        linhas = sem_secoes(sem_cabecalho(linhas), args.secao_nova)
        corpo = conteudo(linhas, nome, antigo, novos_norm)
        todos_novos += corpo
        erro = subsequencia(corpo, base)
        if erro is not None:
            fora_de_ordem.append((nome, corpo[erro]))

    faltam = Counter(base) - Counter(todos_novos)
    sobram = Counter(todos_novos) - Counter(base)
    for titulo, itens in (("Só no antigo", faltam), ("Só nos novos", sobram)):
        for linha, vezes in itens.items():
            print(f"{titulo} ({vezes}x): {linha[:160]}")
    for nome, linha in fora_de_ordem:
        print(f"Fora de ordem em {nome}: {linha[:160]}")

    ok = not (faltam or sobram or fora_de_ordem)
    print(f"{len(base)} linhas não vazias no antigo, {len(todos_novos)} nos novos: {'OK' if ok else 'DIFERENÇA'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
