"""Consumo de pendências com a conversa travada e sem uso do modelo."""

from dataclasses import replace

from app.agenda import servico
from app.agenda.base import AgendamentoNaoEncontrado
from app.agenda.regras import ConfiguracaoInvalida, RegraViolada
from app.core.confirmacao import ACEITAR, AMBIGUO, COMUM, RECUSAR, RETOMAR, interpretar_confirmacao
from app.core.conversas import gravar_estado
from app.core.estados import AGUARDANDO_CONFIRMACAO, COLETANDO_INFO, ESCALADA, IDLE
from app.core.fuso import para_fuso_clinica
from app.core.pendencias_conversa import (
    VALIDADE_HANDOFF,
    fuso_clinica,
    resumo_acao,
    texto_confirmacao,
    texto_opcoes_urgencia,
)
from app.handoff.abertura import abrir_handoff
from app.mensagens.fixas import (
    MENSAGEM_AGENDAMENTO_CONFIRMADO,
    MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO,
    MENSAGEM_ALTERACAO_AGENDA_PENDENTE,
    MENSAGEM_ATENDIMENTO_INDISPONIVEL,
    MENSAGEM_CONFIRMACAO_RECUSADA,
    MENSAGEM_CONFIRMACAO_VENCIDA,
    MENSAGEM_CONVENIO_NAO_LOCALIZADO,
    MENSAGEM_HORARIO_OCUPADO,
    MENSAGEM_PROXIMOS_HORARIOS,
)
from app.tools.agendamento import PERGUNTAS, resolver_convenio


def _alternativas(travada, acao, agora):
    fuso = fuso_clinica(travada)
    dia = para_fuso_clinica(acao.inicio, fuso).date()
    try:
        resultado = servico.disponibilidade(
            travada, profissional_id=acao.profissional_id, servico_id=acao.servico_id,
            dia=dia, agora=agora, excluir_conflitos_do_contato=True,
            abrir_handoff_em_configuracao_invalida=False,
        )
    except (ConfiguracaoInvalida, RegraViolada):
        return MENSAGEM_HORARIO_OCUPADO
    horarios = ", ".join(f"{para_fuso_clinica(horario, fuso):%H:%M}" for horario in resultado.horarios[:3])
    return (
        MENSAGEM_HORARIO_OCUPADO + MENSAGEM_PROXIMOS_HORARIOS.format(horarios=horarios)
        if horarios else MENSAGEM_HORARIO_OCUPADO
    )


def _confirmar_agenda(travada, agora, mensagem_id):
    acao = travada.acao
    if acao.tipo != "agendar":
        return MENSAGEM_ALTERACAO_AGENDA_PENDENTE
    coleta = travada.coleta
    if not coleta.nome:
        gravar_estado(travada, COLETANDO_INFO, coleta=coleta)
        return PERGUNTAS["nome"]
    convenio = resolver_convenio(travada, coleta.convenio) if coleta.convenio else None
    if coleta.convenio and convenio is None:
        gravar_estado(travada, COLETANDO_INFO, coleta=replace(coleta, convenio=None))
        return MENSAGEM_CONVENIO_NAO_LOCALIZADO

    try:
        resultado = servico.criar(
            travada, profissional_id=acao.profissional_id, servico_id=acao.servico_id,
            inicio=acao.inicio, agora=agora, mensagem_id=mensagem_id,
            dados_paciente={
                "nome": coleta.nome, "nascimento": coleta.data_nascimento, "convenio": convenio,
            },
        )
        resposta = (
            MENSAGEM_ATENDIMENTO_INDISPONIVEL if resultado.handoff
            else MENSAGEM_AGENDAMENTO_CONFIRMADO.format(resumo=resumo_acao(travada))
        )
    except RegraViolada:
        resposta = _alternativas(travada, acao, agora)
    gravar_estado(travada, IDLE)
    return resposta


def _confirmar_handoff(travada, agora, mensagem_id):
    oferta = travada.oferta
    profissional_id = None
    if oferta.agendamento_id is not None:
        try:
            agendamento = servico.agendamento_ativo(travada, oferta.agendamento_id)
        except AgendamentoNaoEncontrado:
            gravar_estado(travada, IDLE)
            return MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO
        profissional_id = agendamento.profissional_id
    elif oferta.motivo == "urgencia" and travada.acao:
        profissional_id = travada.acao.profissional_id
    aberto = abrir_handoff(
        travada, oferta.motivo, agora=agora, mensagem_id=mensagem_id,
        agendamento_id=oferta.agendamento_id, profissional_id=profissional_id,
    )
    gravar_estado(travada, ESCALADA)
    return aberto.texto_paciente


def tratar_confirmacao(travada, conteudo, agora, mensagem_id):
    """Retorna a resposta fixa se a mensagem for consumida aqui."""
    acao, oferta = travada.acao, travada.oferta
    interpretacao = interpretar_confirmacao(conteudo, oferta=oferta, acao=acao)
    if oferta:
        if agora > oferta.em + VALIDADE_HANDOFF or interpretacao == COMUM:
            gravar_estado(travada, IDLE)
            return None
        if interpretacao == AMBIGUO:
            return texto_opcoes_urgencia(travada)
        if interpretacao == RETOMAR:
            if agora >= acao.expira_em:
                gravar_estado(travada, IDLE)
                return MENSAGEM_CONFIRMACAO_VENCIDA
            gravar_estado(travada, AGUARDANDO_CONFIRMACAO, acao=acao, coleta=travada.coleta)
            return texto_confirmacao(travada)
        if interpretacao == ACEITAR:
            return _confirmar_handoff(travada, agora, mensagem_id)
    elif acao:
        if agora >= acao.expira_em:
            gravar_estado(travada, IDLE)
            return MENSAGEM_CONFIRMACAO_VENCIDA if interpretacao != COMUM else None
        if interpretacao == ACEITAR:
            return _confirmar_agenda(travada, agora, mensagem_id)
    if interpretacao == RECUSAR:
        gravar_estado(travada, IDLE)
        return MENSAGEM_CONFIRMACAO_RECUSADA
    return None
