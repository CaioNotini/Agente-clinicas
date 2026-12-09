"""Condições de cadastro para propor um agendamento na conversa travada."""
import structlog
from sqlalchemy import text

from app.mensagens.fixas import CADASTRO_NAO_CONFIGURADO

log = structlog.get_logger(__name__)
PERGUNTAS = {
    "nome": "Qual é o nome completo do paciente?",
    "data_nascimento": "Qual é a data de nascimento do paciente?",
    "convenio": "Qual é o convênio do paciente?",
}


def propor_agendamento(travada, dados_paciente, *, gravar_proposta):
    """Valida o cadastro antes de delegar a gravação na mesma conversa travada."""
    campos = travada.session.execute(
        text(
            "SELECT nome_campo, obrigatorio FROM campos_cadastro "
            "WHERE tenant_id = :tenant ORDER BY ordem"
        ),
        {"tenant": travada.tenant_id},
    ).all()
    if not campos:
        log.warning("cadastro não configurado", tenant_id=travada.tenant_id)
        return CADASTRO_NAO_CONFIGURADO

    obrigatorios = ["nome", *(campo for campo, exigido in campos if exigido)]
    for campo in obrigatorios:
        valor = dados_paciente.get(campo)
        if valor is None or not str(valor).strip():
            return PERGUNTAS[campo]
    return gravar_proposta()
