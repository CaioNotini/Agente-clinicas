"""Verifica a consistencia de docs/ e do CLAUDE.md sem gastar tokens.

Uso: python -m scripts.verificar_docs [--raiz CAMINHO]

Sai com 1 se houver algum erro. Alertas sao impressos, mas nao reprovam.
So usa a biblioteca padrao.
"""

import argparse
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

# Dono de cada tipo de ID: o unico arquivo onde o ID pode ser definido.
# Muda quando a arquitetura for dividida (fase 2 do plano-docs.md).
DONOS_ID = {
    "P": "docs/pendencias.md",
    "Q": "docs/arquitetura.md",
    "D": "docs/arquitetura.md",
}
ENTRADA = "docs/status.md"
MAX_CLIQUES = 2
MAX_LINHAS_STATUS = 60
CAMPOS_CABECALHO = ("Papel:", "Entrada:", "Relaciona-se com:")
LINHAS_CABECALHO = 12

# Isentos so da checagem de travessao e ponto e virgula. As outras valem para todos.
# Prefixo terminado em "/" isenta a pasta inteira.
ISENTOS_PONTUACAO = (
    # Registro historico, nao deve ser editado. Isencao permanente.
    "docs/diagnosticos/",
    "docs/arquivo/",
    # Texto dos principios e do desenvolvedor. Isento ate a fase 6 do plano-docs.md.
    "docs/principios.md",
)

RE_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)>?(?:\s+[\"'][^\"']*[\"'])?\s*\)")
RE_ESQUEMA = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
RE_ANCORA_LINHA = re.compile(r"^L(\d+)(?:-L(\d+))?$")
RE_CODIGO_INLINE = re.compile(r"(`+)(.+?)\1")
RE_ENTIDADE = re.compile(r"&(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);")
RE_CERCA = re.compile(r"^ {0,3}(`{3,}|~{3,})")
RE_TITULO = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
RE_ID = re.compile(r"\b(P-\d{3}|Q-\d{2}|D-\d{2})\b")
# Um ID e definido por uma linha de tabela que comeca com ele ou por um titulo so com ele.
# Em pendencias.md, as ativas usam titulo e as resolvidas usam linha de tabela.
RE_DEFINICAO = re.compile(
    r"^\s*\|\s*(P-\d{3}|Q-\d{2}|D-\d{2})\s*\||^ {0,3}#{1,6}\s+(P-\d{3}|Q-\d{2}|D-\d{2})\s*$"
)
RE_LINK_MD = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Travessao e meia-risca, usada no lugar do travessao.
PROIBIDOS = {"—": "travessão", "–": "meia-risca", ";": "ponto e vírgula"}

LINK_QUEBRADO = "link quebrado"
ANCORA = "âncora inexistente"
CABECALHO = "cabeçalho ausente"
ALCANCE = "fora do alcance de status.md"
PONTUACAO = "travessão ou ponto e vírgula"
ID_INEXISTENTE = "ID inexistente"
ID_DUPLICADO = "ID duplicado"
ID_FORA_DONO = "ID definido fora do dono"
STATUS_LONGO = "status.md longo"


@dataclass(frozen=True)
class Problema:
    tipo: str
    arquivo: str
    linha: int
    mensagem: str
    alerta: bool = False


def _rel(raiz: Path, caminho: Path) -> str:
    try:
        return caminho.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return caminho.as_posix()


def _isento(rel: str) -> bool:
    return any(rel == i or (i.endswith("/") and rel.startswith(i)) for i in ISENTOS_PONTUACAO)


def linhas_sem_codigo(texto: str):
    """Gera (numero, linha) fora de blocos cercados, sem o codigo inline."""
    cerca = None
    for numero, linha in enumerate(texto.splitlines(), start=1):
        marca = RE_CERCA.match(linha)
        if cerca:
            if marca and marca.group(1)[0] == cerca[0] and len(marca.group(1)) >= len(cerca):
                cerca = None
            continue
        if marca:
            cerca = marca.group(1)
            continue
        yield numero, RE_CODIGO_INLINE.sub("", linha)


def slug(titulo: str) -> str:
    """Ancora no formato do GitHub: minusculas, acentos mantidos, sem pontuacao."""
    texto = RE_LINK_MD.sub(r"\1", titulo).strip().lower()
    texto = re.sub(r"[^\w\- ]", "", texto)
    return texto.replace(" ", "-")


def ancoras(texto: str) -> set[str]:
    vistas: dict[str, int] = {}
    resultado = set()
    cerca = None
    for linha in texto.splitlines():
        marca = RE_CERCA.match(linha)
        if cerca:
            if marca and marca.group(1)[0] == cerca[0] and len(marca.group(1)) >= len(cerca):
                cerca = None
            continue
        if marca:
            cerca = marca.group(1)
            continue
        titulo = RE_TITULO.match(linha)
        if not titulo:
            continue
        base = slug(titulo.group(2))
        repeticoes = vistas.get(base, 0)
        vistas[base] = repeticoes + 1
        resultado.add(base if repeticoes == 0 else f"{base}-{repeticoes}")
    return resultado


def links(texto: str):
    """Gera (numero, alvo) de cada link markdown fora de codigo."""
    for numero, linha in linhas_sem_codigo(texto):
        for achado in RE_LINK.finditer(linha):
            yield numero, achado.group(1)


def _resolver(raiz: Path, origem: Path, caminho: str) -> Path:
    if caminho.startswith("/"):
        return raiz / caminho.lstrip("/")
    return origem.parent / caminho


class Verificador:
    def __init__(self, raiz: Path):
        self.raiz = raiz
        self.problemas: list[Problema] = []
        self.textos: dict[Path, str] = {}
        self.isentos: list[str] = []

    def _texto(self, caminho: Path) -> str:
        caminho = caminho.resolve()
        if caminho not in self.textos:
            self.textos[caminho] = caminho.read_text(encoding="utf-8", errors="replace")
        return self.textos[caminho]

    def _add(self, tipo, arquivo, linha, mensagem, alerta=False):
        self.problemas.append(Problema(tipo, _rel(self.raiz, arquivo), linha, mensagem, alerta))

    def executar(self) -> list[Problema]:
        docs = sorted((self.raiz / "docs").rglob("*.md"))
        claude = self.raiz / "CLAUDE.md"
        todos = docs + ([claude] if claude.exists() else [])
        for arquivo in todos:
            self.verificar_links(arquivo)
            if _isento(_rel(self.raiz, arquivo)):
                self.isentos.append(_rel(self.raiz, arquivo))
            else:
                self.verificar_pontuacao(arquivo)
        for arquivo in docs:
            self.verificar_cabecalho(arquivo)
        self.verificar_alcance(docs)
        self.verificar_ids(todos)
        self.verificar_tamanho_status()
        return self.problemas

    def verificar_links(self, arquivo: Path):
        for numero, alvo in links(self._texto(arquivo)):
            if RE_ESQUEMA.match(alvo):
                continue
            caminho, _, ancora = alvo.partition("#")
            caminho, ancora = unquote(caminho), unquote(ancora)
            destino = _resolver(self.raiz, arquivo, caminho) if caminho else arquivo
            if not destino.exists():
                self._add(LINK_QUEBRADO, arquivo, numero, f"{alvo} não existe")
                continue
            if ancora and destino.is_file():
                self._verificar_ancora(arquivo, numero, alvo, destino, ancora)

    def _verificar_ancora(self, arquivo, numero, alvo, destino: Path, ancora: str):
        por_linha = RE_ANCORA_LINHA.match(ancora)
        if por_linha:
            total = len(self._texto(destino).splitlines())
            ultima = int(por_linha.group(2) or por_linha.group(1))
            if ultima > total:
                self._add(ANCORA, arquivo, numero, f"{alvo}: o arquivo tem {total} linhas")
            return
        if destino.suffix.lower() != ".md":
            return
        if ancora.lower() not in ancoras(self._texto(destino)):
            self._add(ANCORA, arquivo, numero, f"{alvo}: título não encontrado")

    def verificar_cabecalho(self, arquivo: Path):
        inicio = [linha.strip() for linha in self._texto(arquivo).splitlines()[:LINHAS_CABECALHO]]
        faltam = [c for c in CAMPOS_CABECALHO if not any(l.startswith(c) for l in inicio)]
        if faltam:
            self._add(CABECALHO, arquivo, 1, "falta " + ", ".join(faltam))

    def verificar_alcance(self, docs: list[Path]):
        entrada = (self.raiz / ENTRADA).resolve()
        if not entrada.exists():
            self._add(ALCANCE, entrada, 1, f"{ENTRADA} não existe")
            return
        distancia = {entrada: 0}
        fila = deque([entrada])
        while fila:
            atual = fila.popleft()
            if distancia[atual] == MAX_CLIQUES:
                continue
            for _, alvo in links(self._texto(atual)):
                if RE_ESQUEMA.match(alvo):
                    continue
                caminho = unquote(alvo.partition("#")[0])
                if not caminho:
                    continue
                destino = _resolver(self.raiz, atual, caminho).resolve()
                if destino.suffix.lower() == ".md" and destino.is_file() and destino not in distancia:
                    distancia[destino] = distancia[atual] + 1
                    fila.append(destino)
        for arquivo in docs:
            if arquivo.resolve() not in distancia:
                self._add(ALCANCE, arquivo, 1, f"a mais de {MAX_CLIQUES} cliques de {ENTRADA}")

    def verificar_pontuacao(self, arquivo: Path):
        for numero, linha in linhas_sem_codigo(self._texto(arquivo)):
            # O alvo de um link e um caminho ou URL, nao texto em prosa.
            linha = RE_ENTIDADE.sub("", RE_LINK.sub("]()", linha))
            achados = [nome for simbolo, nome in PROIBIDOS.items() if simbolo in linha]
            if achados:
                self._add(PONTUACAO, arquivo, numero, ", ".join(achados))

    def verificar_ids(self, arquivos: list[Path]):
        definicoes: dict[str, list[tuple[Path, int]]] = defaultdict(list)
        citacoes: list[tuple[str, Path, int]] = []
        for arquivo in arquivos:
            for numero, linha in linhas_sem_codigo(self._texto(arquivo)):
                definicao = RE_DEFINICAO.match(linha)
                id_definido = inicio_definido = None
                if definicao:
                    grupo = 1 if definicao.group(1) else 2
                    id_definido, inicio_definido = definicao.group(grupo), definicao.start(grupo)
                    definicoes[id_definido].append((arquivo, numero))
                for achado in RE_ID.finditer(linha):
                    if achado.start(1) != inicio_definido:
                        citacoes.append((achado.group(1), arquivo, numero))

        validos = set()
        for id_, locais in definicoes.items():
            dono = (self.raiz / DONOS_ID[id_[0]]).resolve()
            no_dono = [local for local in locais if local[0].resolve() == dono]
            if no_dono:
                validos.add(id_)
            for arquivo, numero in locais:
                if arquivo.resolve() != dono:
                    self._add(ID_FORA_DONO, arquivo, numero, f"{id_} só pode ser definido em {DONOS_ID[id_[0]]}")
            for arquivo, numero in no_dono[1:]:
                self._add(ID_DUPLICADO, arquivo, numero, f"{id_} já definido na linha {no_dono[0][1]}")

        for id_, arquivo, numero in citacoes:
            if id_ not in validos:
                self._add(ID_INEXISTENTE, arquivo, numero, f"{id_} não está definido em {DONOS_ID[id_[0]]}")

    def verificar_tamanho_status(self):
        status = self.raiz / ENTRADA
        if status.exists():
            total = len(self._texto(status).splitlines())
            if total > MAX_LINHAS_STATUS:
                self._add(STATUS_LONGO, status, 1, f"{total} linhas, meta de até {MAX_LINHAS_STATUS}", alerta=True)


def verificar(raiz: Path) -> list[Problema]:
    return Verificador(raiz).executar()


def relatorio(problemas: list[Problema], isentos: int = 0) -> str:
    saida = [f"Isentos da checagem de travessão e ponto e vírgula: {isentos} arquivo(s)\n"]
    for titulo, alerta in (("ERROS", False), ("ALERTAS", True)):
        grupo = [p for p in problemas if p.alerta == alerta]
        saida.append(f"{titulo}: {len(grupo)}")
        por_tipo: dict[str, list[Problema]] = defaultdict(list)
        for problema in grupo:
            por_tipo[problema.tipo].append(problema)
        for tipo, itens in por_tipo.items():
            saida.append(f"\n  [{tipo}] {len(itens)}")
            for p in sorted(itens, key=lambda p: (p.arquivo, p.linha)):
                saida.append(f"    {p.arquivo}:{p.linha}  {p.mensagem}")
        saida.append("")
    return "\n".join(saida)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    verificador = Verificador(args.raiz)
    problemas = verificador.executar()
    print(relatorio(problemas, len(verificador.isentos)))
    return 1 if any(not p.alerta for p in problemas) else 0


if __name__ == "__main__":
    sys.exit(main())
