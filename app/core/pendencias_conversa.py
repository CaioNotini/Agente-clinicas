"""Ações pendentes e ofertas na linha da conversa travada (ADR 0016)."""

from datetime import timedelta

from sqlalchemy import text

from app.agenda import servico
from app.core.conversas import AcaoAgenda, OfertaHandoff, gravar_estado
from app.core.estados import AGUARDANDO_CONFIRMACAO, ENCERRADA, ESCALADA, IDLE
from app.core.fuso import para_fuso_clinica
from app.mensagens.fixas import (
    MENSAGEM_CONFIRMACAO_AGENDA,
    MENSAGEM_OFERTA_URGENCIA_COM_AGENDA,
)


VALIDADE_AGENDA = timedelta(minutes=15)
VALIDADE_HANDOFF = timedelta(hours=1)


def propor_acao(travada, tipo, agora, **campos):
    acao = AcaoAgenda(tipo=tipo, expira_em=agora + VALIDADE_AGENDA, **campos)
    if tipo == "agendar":
        gravar_estado(travada, AGUARDANDO_CONFIRMACAO, acao=acao, coleta=travada.coleta)
    else:
        gravar_estado(travada, AGUARDANDO_CONFIRMACAO, acao=acao)


def oferecer_handoff(travada, motivo, agora, *, agendamento_id=None):
    """A oferta nunca abre o handoff. Apenas a urgência mantém a agenda suspensa."""
    if travada.human_mode or travada.estado_conversa == ESCALADA:
        return False
    if agendamento_id is not None:
        servico.agendamento_ativo(travada, agendamento_id)
    if travada.estado_conversa == ENCERRADA:
        gravar_estado(travada, IDLE)
    oferta = OfertaHandoff(motivo, agora, agendamento_id)
    if motivo == "urgencia":
        gravar_estado(travada, AGUARDANDO_CONFIRMACAO, acao=travada.acao, oferta=oferta, coleta=travada.coleta)
    else:
        gravar_estado(travada, AGUARDANDO_CONFIRMACAO, oferta=oferta)
    return True


def fuso_clinica(travada):
    return travada.session.execute(
        text("SELECT fuso FROM clinicas WHERE tenant_id = :tenant"), {"tenant": travada.tenant_id},
    ).scalar_one()


def resumo_acao(travada):
    acao = travada.acao
    if acao.tipo == "cancelar":
        return "o pedido de cancelamento"
    if acao.tipo == "remarcar":
        return "o pedido de remarcação"
    profissional = travada.session.execute(
        text("SELECT nome FROM profissionais WHERE tenant_id = :tenant AND id = :id"),
        {"tenant": travada.tenant_id, "id": acao.profissional_id},
    ).scalar_one()
    inicio = para_fuso_clinica(acao.inicio, fuso_clinica(travada))
    return f"o agendamento de {inicio:%d/%m às %H:%M} com {profissional}"


def texto_confirmacao(travada):
    return MENSAGEM_CONFIRMACAO_AGENDA.format(resumo=resumo_acao(travada))


def texto_opcoes_urgencia(travada):
    return MENSAGEM_OFERTA_URGENCIA_COM_AGENDA.format(resumo=resumo_acao(travada))
