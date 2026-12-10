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
    "Responda sim para encaminhar seu pedido à equipe da clínica ou não para recusar."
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
    "Responda sim para encaminhar seu pedido à equipe da clínica ou não para recusar."
)

MENSAGEM_CONFIRMACAO_AGENDA = "Posso confirmar {resumo}?\n1 Confirmar\n2 Não confirmar"
MENSAGEM_CONFIRMACAO_VENCIDA = (
    "O prazo de confirmação terminou. Escolha o horário novamente para eu pedir uma nova confirmação."
)
MENSAGEM_HORARIO_OCUPADO = "Esse horário ficou indisponível."
MENSAGEM_PROXIMOS_HORARIOS = " Outros horários disponíveis no dia: {horarios}."
MENSAGEM_AGENDAMENTO_CONFIRMADO = "Agendamento confirmado: {resumo}."
MENSAGEM_ALTERACAO_AGENDA_PENDENTE = "Ainda não posso confirmar essa alteração por aqui."
MENSAGEM_CONFIRMACAO_RECUSADA = "Tudo bem, a solicitação não foi confirmada."
MENSAGEM_OFERTA_URGENCIA_COM_AGENDA = (
    "1 para avisar o profissional\n2 para continuar com {resumo}"
)
MENSAGEM_OFERTA_HANDOFF = "Responda sim para avisar a equipe da clínica ou não para recusar."
MENSAGEM_CANCELAMENTO_FORA_JANELA = (
    "O cancelamento precisa ser avaliado pela equipe. " + MENSAGEM_OFERTA_HANDOFF
)
MENSAGEM_SEM_INFORMACAO_BASE = "Não tenho essa informação por aqui."
MENSAGEM_BLOQUEIO_CLINICO_BASE = "Não consigo responder dúvidas sobre sintomas, remédios ou tratamentos por aqui."
MENSAGEM_DADOS_INVALIDOS = "Preciso que você confira os dados informados."
MENSAGEM_CONVENIO_NAO_LOCALIZADO = "Não encontrei esse convênio no cadastro da clínica."
MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO = "Não encontrei um agendamento ativo para esse pedido."
MENSAGEM_CLINICA_NAO_ATENDE_MENORES = "A clínica não atende menores de idade."
MENSAGEM_RESPONSAVEL_ACOMPANHA = "O paciente deve vir acompanhado de um responsável."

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
    "CADASTRO_NAO_CONFIGURADO": CADASTRO_NAO_CONFIGURADO,
    "MENSAGEM_CONFIRMACAO_AGENDA": MENSAGEM_CONFIRMACAO_AGENDA,
    "MENSAGEM_CONFIRMACAO_VENCIDA": MENSAGEM_CONFIRMACAO_VENCIDA,
    "MENSAGEM_HORARIO_OCUPADO": MENSAGEM_HORARIO_OCUPADO,
    "MENSAGEM_PROXIMOS_HORARIOS": MENSAGEM_PROXIMOS_HORARIOS,
    "MENSAGEM_AGENDAMENTO_CONFIRMADO": MENSAGEM_AGENDAMENTO_CONFIRMADO,
    "MENSAGEM_ALTERACAO_AGENDA_PENDENTE": MENSAGEM_ALTERACAO_AGENDA_PENDENTE,
    "MENSAGEM_CONFIRMACAO_RECUSADA": MENSAGEM_CONFIRMACAO_RECUSADA,
    "MENSAGEM_OFERTA_URGENCIA_COM_AGENDA": MENSAGEM_OFERTA_URGENCIA_COM_AGENDA,
    "MENSAGEM_OFERTA_HANDOFF": MENSAGEM_OFERTA_HANDOFF,
    "MENSAGEM_CANCELAMENTO_FORA_JANELA": MENSAGEM_CANCELAMENTO_FORA_JANELA,
    "MENSAGEM_SEM_INFORMACAO_BASE": MENSAGEM_SEM_INFORMACAO_BASE,
    "MENSAGEM_BLOQUEIO_CLINICO_BASE": MENSAGEM_BLOQUEIO_CLINICO_BASE,
    "MENSAGEM_DADOS_INVALIDOS": MENSAGEM_DADOS_INVALIDOS,
    "MENSAGEM_CONVENIO_NAO_LOCALIZADO": MENSAGEM_CONVENIO_NAO_LOCALIZADO,
    "MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO": MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO,
    "MENSAGEM_CLINICA_NAO_ATENDE_MENORES": MENSAGEM_CLINICA_NAO_ATENDE_MENORES,
    "MENSAGEM_RESPONSAVEL_ACOMPANHA": MENSAGEM_RESPONSAVEL_ACOMPANHA,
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
