"""Mensagens fixas de urgencia e clinico_bloqueado, e texto de handoff (ADR 0009).

A de urgencia orienta 192 / pronto-socorro de forma incondicional e nunca usa o
texto de handoff da clinica. O texto de handoff ao paciente tem um padrao neutro, e
o prazo so aparece quando a clinica o informa.

contem_apenas_latino barra caractere fora do alfabeto latino, porque um caractere
cirilico visualmente identico ja passou despercebido numa revisao. As mensagens
fixas ainda passam por revisao clinica antes do piloto (etapa 20).
"""
import unicodedata
from typing import Optional

MENSAGEM_URGENCIA = (
    "Se for uma emergência, ligue agora para o SAMU no 192 ou vá ao pronto-socorro mais próximo. "
    "Este canal não faz atendimento de urgência. "
    "Se você estiver passando por um momento difícil e precisar conversar, o CVV atende 24h, de graça, pelo 188."
)

MENSAGEM_OFERTA_AVISO_URGENCIA = "Quer que eu avise a clínica sobre a sua mensagem?"

MENSAGEM_OFERTA_ATENDIMENTO = (
    "Prefere falar com o profissional ou seguir com o agendamento?"
)

MENSAGEM_CLINICO_BLOQUEADO = (
    "Não consigo responder dúvidas sobre sintomas, remédios ou tratamentos por aqui. "
    + MENSAGEM_OFERTA_ATENDIMENTO
)

# Pergunta administrativa sem resposta no conteudo da clinica (decisao 2, tarefa 8.8).
# O agente nao inventa: diz que nao tem e oferece as duas opcoes, sem abrir handoff.
# {destino} e quem recebe o encaminhamento. Ate a P-004 (destinatario padrao do
# handoff, antes da etapa 9), vale DESTINO_PADRAO.
DESTINO_PADRAO = "a equipe da clínica"
CADASTRO_NAO_CONFIGURADO = (
    "Não consigo concluir o agendamento por aqui. "
    "Quer que eu encaminhe seu pedido para a equipe da clínica?"
)

_OFERTA_ENCAMINHAR = (
    "Quer que eu passe sua pergunta para {destino}? "
    "Ou, se preferir, podemos seguir com seu atendimento.\n"
    "1 Sim, encaminhar\n"
    "2 Seguir com o atendimento"
)

MENSAGEM_SEM_INFORMACAO = "Não tenho essa informação por aqui. " + _OFERTA_ENCAMINHAR

# Pergunta coberta so em parte: vem depois da resposta do modelo, que ja pode dizer de
# forma neutra que nao tem a parte que falta. Por isso o texto fixo e so a oferta.
MENSAGEM_SEM_INFORMACAO_PARCIAL = _OFERTA_ENCAMINHAR

MENSAGEM_LIMITE_FERRAMENTAS = (
    "Não consegui concluir a consulta de horários. "
    "Quer que eu encaminhe seu pedido para a equipe da clínica?"
)

MENSAGEM_ATENDIMENTO_INDISPONIVEL = (
    "O atendimento está indisponível no momento. Por favor, tente novamente mais tarde."
)

HANDOFF_TEXTO_PACIENTE_PADRAO = (
    "Vou encaminhar seu atendimento para uma pessoa da equipe. "
    "Em breve você recebe um retorno por aqui."
)

# Textos fixos cobertos pelo teste de charset
MENSAGENS_FIXAS = {
    "MENSAGEM_URGENCIA": MENSAGEM_URGENCIA,
    "MENSAGEM_CLINICO_BLOQUEADO": MENSAGEM_CLINICO_BLOQUEADO,
    "MENSAGEM_OFERTA_AVISO_URGENCIA": MENSAGEM_OFERTA_AVISO_URGENCIA,
    "MENSAGEM_OFERTA_ATENDIMENTO": MENSAGEM_OFERTA_ATENDIMENTO,
    "HANDOFF_TEXTO_PACIENTE_PADRAO": HANDOFF_TEXTO_PACIENTE_PADRAO,
    "MENSAGEM_SEM_INFORMACAO": MENSAGEM_SEM_INFORMACAO,
    "MENSAGEM_SEM_INFORMACAO_PARCIAL": MENSAGEM_SEM_INFORMACAO_PARCIAL,
    "MENSAGEM_LIMITE_FERRAMENTAS": MENSAGEM_LIMITE_FERRAMENTAS,
    "MENSAGEM_ATENDIMENTO_INDISPONIVEL": MENSAGEM_ATENDIMENTO_INDISPONIVEL,
}


def contem_apenas_latino(texto: str) -> bool:
    """True se toda letra de texto for do alfabeto latino.

    Pontuacao, digitos e espacos sao ignorados. Letras acentuadas do portugues
    continuam validas, porque sao do script latino. Uma letra cirilica ou grega
    reprova.
    """
    for caractere in texto:
        if caractere.isalpha() and not unicodedata.name(caractere, "").startswith(
            "LATIN"
        ):
            return False
    return True


def montar_texto_handoff_paciente(
    texto_clinica: Optional[str], prazo_minutos: Optional[int]
) -> str:
    """Texto informado ao paciente quando um handoff e aberto.

    Usa o texto da clinica, ou o padrao neutro quando ela nao preenche. O prazo so
    entra quando a clinica o define (prazo_minutos nao nulo).
    """
    base = texto_clinica if texto_clinica else HANDOFF_TEXTO_PACIENTE_PADRAO
    if prazo_minutos is None:
        return base
    return f"{base} O prazo de resposta é de até {prazo_minutos} minutos."


def montar_sem_informacao(
    destino: str = DESTINO_PADRAO, *, parcial: bool = False
) -> str:
    """Mensagem de sem informacao com o destino do encaminhamento (decisao 2)."""
    modelo = MENSAGEM_SEM_INFORMACAO_PARCIAL if parcial else MENSAGEM_SEM_INFORMACAO
    return modelo.format(destino=destino)
