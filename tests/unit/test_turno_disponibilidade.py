from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from structlog.testing import capture_logs

from app.core import prazo_job
from app.jobs.worker import LIMITE_LOCK_SEGUNDOS
from app.llm.base import ChamadaFerramenta, RespostaLLM
from app.mensagens.fixas import MENSAGEM_LIMITE_FERRAMENTAS
from app.tools import turno_disponibilidade as turno


ENTRADA = {"profissional_id": 1, "servico_id": 2, "dia": "2027-03-04"}
RESPOSTA = RespostaLLM("Resposta fictícia", (), "end_turn", 10, 10, 1, "fake", None)


def _pedir(nome="verificar_disponibilidade", entrada=ENTRADA):
    return replace(
        RESPOSTA,
        chamadas_ferramenta=(ChamadaFerramenta("toolu_teste", nome, entrada),),
        motivo_parada="tool_use",
    )


def _rodar(estado, cliente, monkeypatch, *, human_mode=False):
    travada = SimpleNamespace(estado_conversa=estado, human_mode=human_mode, tenant_id="teste")
    monkeypatch.setattr(turno, "_ler_catalogo", lambda _: [])
    return turno.consultar_no_turno(
        travada, "Texto fictício do paciente", "mensagem-teste",
        cliente=prazo_job.ClienteComPrazo(cliente), job_id=42,
    )


@pytest.mark.parametrize("estado", ["idle", "coletando_info", "aguardando_confirmacao"])
@pytest.mark.parametrize(
    "nome",
    ["propor_agendamento", "propor_cancelamento", "propor_remarcacao", "registrar_dados_paciente"],
)
def test_nunca_expoe_ou_executa_ferramentas_das_proximas_tarefas(estado, nome, monkeypatch):
    agenda = Mock()
    monkeypatch.setattr(turno.servico, "disponibilidade", agenda)
    cliente = Mock()
    cliente.completar.side_effect = [_pedir(nome), RESPOSTA]

    _rodar(estado, cliente, monkeypatch)

    for chamada in cliente.completar.call_args_list:
        assert [f["name"] for f in chamada.kwargs["ferramentas"]] == ["verificar_disponibilidade"]
    retorno = cliente.completar.call_args.kwargs["mensagens"][-1]["content"][0]
    assert retorno["is_error"]
    assert "chamada_rejeitada" in retorno["content"]
    agenda.assert_not_called()


@pytest.mark.parametrize(
    "estado,human_mode", [("escalada", False), ("encerrada", False), ("idle", True)]
)
def test_nao_abre_laco_fora_dos_estados_autorizados(estado, human_mode, monkeypatch):
    cliente = Mock()
    assert _rodar(estado, cliente, monkeypatch, human_mode=human_mode) is None
    cliente.completar.assert_not_called()


def test_teto_de_rodadas_grava_motivo_e_retorna_oferta(monkeypatch):
    agenda = Mock(return_value=turno.servico.ResultadoDisponibilidade(turno.servico.DISPONIVEL))
    monkeypatch.setattr(turno.servico, "disponibilidade", agenda)
    cliente = Mock()
    cliente.completar.return_value = _pedir()

    with capture_logs() as logs:
        resposta = _rodar("idle", cliente, monkeypatch)

    assert resposta == MENSAGEM_LIMITE_FERRAMENTAS
    assert agenda.call_count == 3
    assert cliente.completar.call_count == 4
    assert agenda.call_args.kwargs["mensagem_id"] == "mensagem-teste"
    assert agenda.call_args.kwargs["excluir_conflitos_do_contato"]
    assert [evento["motivo"] for evento in logs] == ["continuar"] * 3 + ["limite_rodadas"]
    assert logs[0]["chamadas"] == [
        {**ENTRADA, "ferramenta": "verificar_disponibilidade", "motivo": "consultado"}
    ]
    assert logs[-1]["chamadas"] == [
        {**ENTRADA, "ferramenta": "verificar_disponibilidade", "motivo": "limite_rodadas"}
    ]
    assert {"duracao_ms", "rodada", "saldo_segundos"} <= logs[0].keys()
    assert "Texto fictício do paciente" not in repr(logs)


def test_prazo_do_job_tem_margem_antes_do_limite_do_worker():
    assert prazo_job.PRAZO_SEGUNDOS + prazo_job.MARGEM_LOCK_SEGUNDOS < LIMITE_LOCK_SEGUNDOS


def test_timeout_diminui_com_o_saldo_e_recusa_chamada_abaixo_do_minimo(monkeypatch):
    relogio = Mock(return_value=0)
    monkeypatch.setattr(prazo_job, "monotonic", relogio)
    sdk = Mock()
    cliente = prazo_job.ClienteComPrazo(sdk)
    cliente.completar()
    relogio.return_value = 183
    cliente.completar()
    relogio.return_value = 196
    with pytest.raises(prazo_job.PrazoJobEsgotado):
        cliente.completar()
    assert [chamada.kwargs["timeout_segundos"] for chamada in sdk.completar.call_args_list] == [60, 17]
