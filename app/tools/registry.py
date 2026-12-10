"""Definições e validação das ferramentas por estado (ADR 0016)."""

from copy import deepcopy
from datetime import date, datetime
from typing import TYPE_CHECKING

from app.core import estados
from app.llm.base import ChamadaFerramenta

if TYPE_CHECKING:
    from app.core.conversas import ConversaTravada


_ID = {"type": "integer", "minimum": 1}
_TEXTO = {"type": "string", "minLength": 1}
_DATA = {"type": "string", "format": "date"}
_INSTANTE = {"type": "string", "format": "date-time"}

_FERRAMENTAS = {
    "verificar_disponibilidade": (
        "Consultar horários disponíveis para um profissional e serviço no dia local.",
        {"profissional_id": _ID, "servico_id": _ID, "dia": _DATA},
        ("profissional_id", "servico_id", "dia"),
    ),
    "propor_agendamento": (
        "Propor um agendamento para confirmação do paciente. Informe o início com fuso horário.",
        {"profissional_id": _ID, "servico_id": _ID, "inicio": _INSTANTE},
        ("profissional_id", "servico_id", "inicio"),
    ),
    "propor_cancelamento": (
        "Propor o cancelamento de um agendamento para confirmação do paciente.",
        {"agendamento_id": _ID},
        ("agendamento_id",),
    ),
    "propor_remarcacao": (
        "Propor novo horário com o mesmo profissional e serviço. Informe o início com fuso horário.",
        {"agendamento_id": _ID, "novo_inicio": _INSTANTE},
        ("agendamento_id", "novo_inicio"),
    ),
    "registrar_dados_paciente": (
        "Informar os dados do paciente obtidos durante a coleta.",
        {"nome": _TEXTO, "data_nascimento": _DATA, "convenio": _TEXTO},
        (),
    ),
}

_POR_ESTADO = {
    estados.IDLE: ("verificar_disponibilidade", "propor_cancelamento", "propor_remarcacao"),
    estados.COLETANDO_INFO: (
        "verificar_disponibilidade", "registrar_dados_paciente", "propor_agendamento",
    ),
    estados.AGUARDANDO_CONFIRMACAO: (
        "verificar_disponibilidade", "propor_agendamento", "propor_cancelamento", "propor_remarcacao",
    ),
    estados.ESCALADA: (),
    estados.ENCERRADA: (),
}


class ChamadaFerramentaInvalida(ValueError):
    """Chamada rejeitada antes da execução de efeitos de domínio."""


def ferramentas_disponiveis(travada: "ConversaTravada") -> list[dict]:
    definicoes = []
    for nome in _POR_ESTADO.get(travada.estado_conversa, ()):
        descricao, propriedades, obrigatorios = _FERRAMENTAS[nome]
        definicoes.append({
            "name": nome,
            "description": descricao,
            "input_schema": {
                "type": "object",
                "properties": deepcopy(propriedades),
                "required": list(obrigatorios),
                "additionalProperties": False,
                "minProperties": 1,
            },
        })
    return definicoes


def _valor_valido(valor, esquema: dict) -> bool:
    if esquema["type"] == "integer":
        return type(valor) is int and valor >= esquema["minimum"]
    if not isinstance(valor, str) or not valor.strip():
        return False
    try:
        if esquema.get("format") == "date":
            return date.fromisoformat(valor).isoformat() == valor
        if esquema.get("format") == "date-time":
            dia, separador, _ = valor.partition("T")
            return (
                bool(separador)
                and date.fromisoformat(dia).isoformat() == dia
                and datetime.fromisoformat(valor).utcoffset() is not None
            )
    except ValueError:
        return False
    return True


def validar_chamada(travada: "ConversaTravada", chamada: ChamadaFerramenta) -> None:
    if chamada.nome not in _POR_ESTADO.get(travada.estado_conversa, ()):
        raise ChamadaFerramentaInvalida("Ferramenta indisponível no estado da conversa.")

    _, propriedades, obrigatorios = _FERRAMENTAS[chamada.nome]
    entrada = chamada.entrada
    if not isinstance(entrada, dict) or not entrada:
        raise ChamadaFerramentaInvalida("A entrada deve ser um objeto com argumentos.")
    if entrada.keys() - propriedades.keys():
        raise ChamadaFerramentaInvalida("A chamada contém argumentos não permitidos.")
    if set(obrigatorios) - entrada.keys():
        raise ChamadaFerramentaInvalida("Faltam argumentos obrigatórios.")
    if any(not _valor_valido(valor, propriedades[campo]) for campo, valor in entrada.items()):
        raise ChamadaFerramentaInvalida("A chamada contém argumentos inválidos.")
