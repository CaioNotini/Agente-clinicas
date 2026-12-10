"""Coleta autorizada e propostas de agendamento na conversa travada."""
from dataclasses import replace
from datetime import date, datetime

import structlog
from sqlalchemy import text

from app.agenda import servico
from app.agenda.base import AgendamentoNaoEncontrado
from app.agenda.regras import ConfiguracaoInvalida, RegraViolada
from app.core.conversas import gravar_estado
from app.core.estados import COLETANDO_INFO
from app.core.fuso import para_fuso_clinica
from app.core.pendencias_conversa import fuso_clinica, oferecer_handoff, propor_acao, texto_confirmacao
from app.mensagens.fixas import (
    CADASTRO_NAO_CONFIGURADO,
    MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO,
    MENSAGEM_ALTERACAO_AGENDA_PENDENTE,
    MENSAGEM_ATENDIMENTO_INDISPONIVEL,
    MENSAGEM_CANCELAMENTO_FORA_JANELA,
    MENSAGEM_CLINICA_NAO_ATENDE_MENORES,
    MENSAGEM_CONVENIO_NAO_LOCALIZADO,
    MENSAGEM_DADOS_INVALIDOS,
    MENSAGEM_HORARIO_OCUPADO,
    MENSAGEM_RESPONSAVEL_ACOMPANHA,
)

log = structlog.get_logger(__name__)
PERGUNTAS = {
    "nome": "Qual é o nome completo do paciente?",
    "data_nascimento": "Qual é a data de nascimento do paciente?",
    "convenio": "Qual é o convênio do paciente?",
}


def ler_campos_cadastro(travada):
    return travada.session.execute(
        text(
            "SELECT nome_campo, obrigatorio FROM campos_cadastro "
            "WHERE tenant_id = :tenant ORDER BY ordem"
        ),
        {"tenant": travada.tenant_id},
    ).all()


def propor_agendamento(travada, dados_paciente, *, gravar_proposta):
    """Valida o cadastro antes de delegar a gravação na mesma conversa travada."""
    campos = ler_campos_cadastro(travada)
    if not campos:
        log.warning("cadastro não configurado", tenant_id=travada.tenant_id)
        return CADASTRO_NAO_CONFIGURADO

    obrigatorios = ["nome", *(campo for campo, exigido in campos if exigido)]
    for campo in obrigatorios:
        valor = dados_paciente.get(campo)
        if valor is None or not str(valor).strip():
            return PERGUNTAS[campo]
    return gravar_proposta()


def resolver_convenio(travada, informado):
    nomes = travada.session.execute(
        text(
            "SELECT nome FROM convenios WHERE tenant_id = :tenant AND ativo "
            "AND lower(btrim(nome)) = lower(btrim(:nome))"
        ),
        {"tenant": travada.tenant_id, "nome": informado},
    ).scalars().all()
    return nomes[0] if len(nomes) == 1 else None


def _registrar_dados(travada, entrada, agora):
    valores = dict(entrada)
    if "nome" in valores:
        valores["nome"] = valores["nome"].strip()
        if len(valores["nome"]) > 200:
            return MENSAGEM_DADOS_INVALIDOS
    if "data_nascimento" in valores:
        nascimento = date.fromisoformat(valores["data_nascimento"])
        if nascimento > para_fuso_clinica(agora, fuso_clinica(travada)).date():
            return MENSAGEM_DADOS_INVALIDOS
        valores["data_nascimento"] = nascimento
    if "convenio" in valores:
        valores["convenio"] = resolver_convenio(travada, valores["convenio"])
        if valores["convenio"] is None:
            return MENSAGEM_CONVENIO_NAO_LOCALIZADO
    gravar_estado(travada, COLETANDO_INFO, coleta=replace(travada.coleta, **valores))
    return None


def _menor_e_politica(travada, inicio):
    nascimento = travada.coleta.data_nascimento
    if nascimento is None:
        return False, True
    dia = para_fuso_clinica(inicio, fuso_clinica(travada)).date()
    idade = dia.year - nascimento.year - ((dia.month, dia.day) < (nascimento.month, nascimento.day))
    if idade >= 18:
        return False, True
    atende = travada.session.execute(
        text("SELECT atende_menores FROM clinicas WHERE tenant_id = :tenant"),
        {"tenant": travada.tenant_id},
    ).scalar_one()
    return True, atende


def _verificar_horario(travada, prof, serv, inicio, agora):
    dia = para_fuso_clinica(inicio, fuso_clinica(travada)).date()
    try:
        disponivel = servico.disponibilidade(
            travada, profissional_id=prof, servico_id=serv, dia=dia, agora=agora,
            excluir_conflitos_do_contato=True, abrir_handoff_em_configuracao_invalida=False,
        )
    except ConfiguracaoInvalida:
        return MENSAGEM_ATENDIMENTO_INDISPONIVEL
    except RegraViolada:
        return MENSAGEM_HORARIO_OCUPADO
    if inicio not in disponivel.horarios:
        return MENSAGEM_HORARIO_OCUPADO
    return None


def _propor_novo(travada, entrada, agora):
    inicio = datetime.fromisoformat(entrada["inicio"])
    prof, serv = entrada["profissional_id"], entrada["servico_id"]
    menor, permitido = _menor_e_politica(travada, inicio)
    if not permitido:
        return MENSAGEM_CLINICA_NAO_ATENDE_MENORES
    erro_horario = _verificar_horario(travada, prof, serv, inicio, agora)
    if erro_horario:
        return erro_horario
    propor_acao(travada, "agendar", agora, profissional_id=prof, servico_id=serv, inicio=inicio)
    confirmacao = texto_confirmacao(travada)
    return f"{MENSAGEM_RESPONSAVEL_ACOMPANHA}\n{confirmacao}" if menor else confirmacao


def executar_ferramenta_agenda(travada, chamada, agora):
    """Executa a ferramenta já validada. Texto retornado encerra o turno."""
    entrada = chamada.entrada
    if chamada.nome == "registrar_dados_paciente":
        return _registrar_dados(travada, entrada, agora)
    if chamada.nome == "propor_agendamento":
        resposta = propor_agendamento(
            travada, vars(travada.coleta), gravar_proposta=lambda: _propor_novo(travada, entrada, agora),
        )
        if resposta == CADASTRO_NAO_CONFIGURADO:
            oferecer_handoff(travada, "cadastro_nao_configurado", agora)
        return resposta

    try:
        agendamento = servico.agendamento_ativo(travada, entrada["agendamento_id"])
    except AgendamentoNaoEncontrado:
        return MENSAGEM_AGENDAMENTO_NAO_LOCALIZADO
    if chamada.nome == "propor_cancelamento":
        try:
            exige_handoff = servico.cancelamento_exige_handoff(travada, agendamento, agora)
        except (ConfiguracaoInvalida, RegraViolada):
            return MENSAGEM_ATENDIMENTO_INDISPONIVEL
        if exige_handoff:
            oferecer_handoff(travada, "cancelamento_fora_janela", agora, agendamento_id=agendamento.id)
            return MENSAGEM_CANCELAMENTO_FORA_JANELA
        propor_acao(travada, "cancelar", agora, agendamento_id=agendamento.id)
    else:
        inicio = datetime.fromisoformat(entrada["novo_inicio"])
        erro_horario = _verificar_horario(
            travada, agendamento.profissional_id, agendamento.servico_id, inicio, agora,
        )
        if erro_horario:
            return erro_horario
        propor_acao(
            travada, "remarcar", agora, agendamento_id=agendamento.id, inicio=inicio,
        )
    return MENSAGEM_ALTERACAO_AGENDA_PENDENTE
