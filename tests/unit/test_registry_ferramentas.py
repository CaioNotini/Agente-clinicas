from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.llm.base import ChamadaFerramenta
from app.tools.agendamento import propor_agendamento
from app.tools.registry import (
    ChamadaFerramentaInvalida,
    ferramentas_disponiveis,
    validar_chamada,
)


ENTRADAS = {
    "verificar_disponibilidade": {"profissional_id": 1, "servico_id": 2, "dia": "2026-12-11"},
    "propor_agendamento": {
        "profissional_id": 1, "servico_id": 2, "inicio": "2026-12-11T09:00:00-03:00",
    },
    "propor_cancelamento": {"agendamento_id": 3},
    "propor_remarcacao": {"agendamento_id": 3, "novo_inicio": "2026-12-11T10:00:00-03:00"},
    "registrar_dados_paciente": {"nome": "Paciente Fictício"},
}
POR_ESTADO = {
    "idle": {"verificar_disponibilidade", "propor_cancelamento", "propor_remarcacao"},
    "coletando_info": {
        "verificar_disponibilidade", "registrar_dados_paciente", "propor_agendamento",
    },
    "aguardando_confirmacao": {
        "verificar_disponibilidade", "propor_agendamento", "propor_cancelamento",
        "propor_remarcacao",
    },
    "escalada": set(),
    "encerrada": set(),
}


@pytest.mark.parametrize("estado,permitidas", POR_ESTADO.items())
def test_expoe_ferramentas_do_estado(estado, permitidas):
    travada = SimpleNamespace(estado_conversa=estado)
    nomes = [definicao["name"] for definicao in ferramentas_disponiveis(travada)]
    assert sorted(nomes) == sorted(permitidas)


@pytest.mark.parametrize("nome,entrada", ENTRADAS.items())
@pytest.mark.parametrize("estado,permitidas", POR_ESTADO.items())
def test_valida_chamada_por_estado(nome, entrada, estado, permitidas):
    travada = SimpleNamespace(estado_conversa=estado)
    chamada = ChamadaFerramenta("teste", nome, entrada)
    if nome in permitidas:
        validar_chamada(travada, chamada)
    else:
        with pytest.raises(ChamadaFerramentaInvalida, match="indisponível"):
            validar_chamada(travada, chamada)


@pytest.mark.parametrize("nome,entrada", ENTRADAS.items())
@pytest.mark.parametrize("campo", ["tenant_id", "contato_telefone", "mensagem_id", "extra"])
def test_rejeita_argumento_externo_ao_contrato(nome, entrada, campo):
    estado = next(estado for estado, permitidas in POR_ESTADO.items() if nome in permitidas)
    travada = SimpleNamespace(estado_conversa=estado)
    chamada = ChamadaFerramenta("teste", nome, {**entrada, campo: "fictício"})
    with pytest.raises(ChamadaFerramentaInvalida, match="não permitidos"):
        validar_chamada(travada, chamada)


@pytest.mark.parametrize(
    "nome,entrada",
    [
        ("desconhecida", {"nome": "Paciente Fictício"}),
        ("propor_agendamento", ["2026-12-11"]),
        ("propor_agendamento", {"profissional_id": 1, "servico_id": 2}),
        ("propor_agendamento", {**ENTRADAS["propor_agendamento"], "profissional_id": True}),
        ("propor_agendamento", {**ENTRADAS["propor_agendamento"], "inicio": "2026-12-11T09:00:00"}),
        ("registrar_dados_paciente", {}),
        ("registrar_dados_paciente", {"nome": " "}),
        ("registrar_dados_paciente", {"data_nascimento": "2000-02-30"}),
    ],
)
def test_rejeita_entrada_invalida(nome, entrada):
    travada = SimpleNamespace(estado_conversa="coletando_info")
    with pytest.raises(ChamadaFerramentaInvalida):
        validar_chamada(travada, ChamadaFerramenta("teste", nome, entrada))


def test_proposta_sem_dado_obrigatorio_nao_e_gravada():
    sessao = Mock()
    sessao.execute.return_value.all.return_value = [("data_nascimento", True)]
    travada = SimpleNamespace(estado_conversa="coletando_info", session=sessao, tenant_id="fictício")
    chamada = ChamadaFerramenta("teste", "propor_agendamento", ENTRADAS["propor_agendamento"])
    gravar = Mock()

    validar_chamada(travada, chamada)
    resposta = propor_agendamento(travada, {"nome": "Paciente Fictício"}, gravar_proposta=gravar)

    assert resposta == "Qual é a data de nascimento do paciente?"
    gravar.assert_not_called()
