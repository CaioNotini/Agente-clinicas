"""Bloco da clinica: a ficha estruturada e o texto permitido inteiro (tarefa 8.7, ADR 0015).

ler_texto_permitido e o unico ponto que le conhecimento_clinica para o contexto. O
filtro por tenant e por categoria 'permitido' fica na propria consulta, antes de o
texto chegar ao prompt: texto bloqueado ou inativo nunca sai do banco por aqui. A
etapa 14 acrescenta a revisao sem mexer neste caminho (revisao do ADR 0014).

O tamanho e medido a cada montagem. O gatilho de reavaliacao do ADR 0015 e o texto
permitido passar de 8.000 tokens. A estimativa usa 2 caracteres por token: no teste
real da tarefa 8.8, o prefixo do prompt deu cerca de 1,9 caractere por token em
portugues. Arredondar para cima faz o aviso sair um pouco cedo, nunca tarde. Acima
do limite, a montagem continua e registra um aviso: o limite no preenchimento fica
para a etapa 14 (P-042). O log leva so numeros, nunca o texto.
"""
from dataclasses import dataclass

import structlog
from sqlalchemy import text

from app.conhecimento.ficha import (
    _DO_TENANT,
    DadosFicha,
    formatar_ficha,
    ids_ficha,
    ler_ficha,
)

log_estruturado = structlog.get_logger(__name__)

LIMITE_TOKENS_TEXTO = 8000
CARACTERES_POR_TOKEN = 2


@dataclass(frozen=True)
class BlocoClinica:
    texto: str
    caracteres_texto_livre: int
    tokens_estimados_texto_livre: int
    tokens_estimados: int
    # IDs dos itens do bloco, ja normalizados, para a rede da P-068 conferir os
    # fatos_usados do modelo. Vazio por padrao, para os blocos de teste montados a mao.
    ids_validos: frozenset = frozenset()


def normalizar_id(bruto: str) -> str:
    """Compara IDs sem colchetes, sem espacos e sem diferenca de maiuscula (P-068)."""
    return "".join(bruto.split()).strip("[]").lower()


def estimar_tokens(caracteres: int) -> int:
    """Estimativa pelo tamanho do texto. O valor real vem dos tokens da avaliacao (8.9)."""
    return -(-caracteres // CARACTERES_POR_TOKEN)


def ler_texto_permitido(session) -> list[tuple[int, str, str]]:
    """(id, titulo, conteudo) do texto permitido e ativo do tenant, em ordem fixa."""
    linhas = session.execute(
        text(
            "SELECT id, titulo, conteudo FROM conhecimento_clinica "
            f"WHERE categoria = 'permitido' AND ativo AND {_DO_TENANT} ORDER BY id"
        )
    )
    return [(linha.id, linha.titulo, linha.conteudo) for linha in linhas]


def _id_texto(entrada_id) -> str:
    """ID estavel de uma entrada de texto livre, pelo id do banco (P-068)."""
    return f"info_{entrada_id}"


def _formatar_texto(entradas: list[tuple[int, str, str]]) -> str:
    if not entradas:
        return ""
    partes = ["Informações da clínica"]
    partes += [
        f"[{_id_texto(entrada_id)}] {titulo}:\n{conteudo}"
        for entrada_id, titulo, conteudo in entradas
    ]
    return "\n\n".join(partes)


def montar(
    dados: DadosFicha, entradas: list[tuple[int, str, str]], *, tenant_id
) -> BlocoClinica:
    """Junta a ficha e o texto, mede e avisa acima do limite. tenant_id so vai ao log.

    ids_validos sai da estrutura do bloco, nunca do texto: um [horarios] escrito no
    texto livre de uma clinica nao vira id valido (P-068).
    """
    texto_livre = _formatar_texto(entradas)
    texto = "\n\n".join(
        parte for parte in (formatar_ficha(dados), texto_livre) if parte
    )
    ids = [*ids_ficha(dados), *(_id_texto(entrada_id) for entrada_id, _, _ in entradas)]
    bloco = BlocoClinica(
        texto=texto,
        caracteres_texto_livre=len(texto_livre),
        tokens_estimados_texto_livre=estimar_tokens(len(texto_livre)),
        tokens_estimados=estimar_tokens(len(texto)),
        ids_validos=frozenset(normalizar_id(item_id) for item_id in ids),
    )
    campos = {
        "tenant_id": tenant_id,
        "entradas": len(entradas),
        "caracteres_texto_livre": bloco.caracteres_texto_livre,
        "tokens_estimados_texto_livre": bloco.tokens_estimados_texto_livre,
        "tokens_estimados": bloco.tokens_estimados,
    }
    log_estruturado.info("bloco_clinica", **campos)
    if bloco.tokens_estimados_texto_livre > LIMITE_TOKENS_TEXTO:
        log_estruturado.warning(
            "bloco_clinica_acima_do_limite", limite_tokens=LIMITE_TOKENS_TEXTO, **campos
        )
    return bloco


def montar_bloco(session) -> BlocoClinica:
    """Bloco do tenant da sessao, com app.tenant_id ja definido na transacao."""
    tenant_id = session.execute(
        text("SELECT current_setting('app.tenant_id')")
    ).scalar()
    return montar(ler_ficha(session), ler_texto_permitido(session), tenant_id=tenant_id)
