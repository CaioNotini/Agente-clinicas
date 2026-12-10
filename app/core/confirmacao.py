"""Parser determinístico de respostas à pendência da conversa."""

import unicodedata


ACEITAR, RECUSAR, RETOMAR, AMBIGUO, COMUM = "aceitar", "recusar", "retomar", "ambiguo", "comum"


def interpretar_confirmacao(texto, *, oferta, acao):
    if oferta is None and acao is None:
        return COMUM
    resposta = "".join(
        caractere for caractere in unicodedata.normalize("NFKD", texto.casefold())
        if not unicodedata.combining(caractere)
    ).strip().rstrip(".!?").strip()
    if oferta is not None:
        if oferta.motivo == "urgencia" and acao is not None:
            return {"1": ACEITAR, "2": RETOMAR, "sim": AMBIGUO}.get(resposta, COMUM)
        return {"sim": ACEITAR, "nao": RECUSAR, "2": RECUSAR}.get(resposta, COMUM)
    if resposta in ("1", "sim", "confirmo", "pode confirmar"):
        return ACEITAR
    if resposta in ("2", "nao", "nao confirmo"):
        return RECUSAR
    return COMUM
