import hashlib
import json
from dataclasses import replace
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from structlog.testing import capture_logs

from app.core import prazo_job
from app.core.conversas import Coleta
from app.jobs.worker import LIMITE_LOCK_SEGUNDOS
from app.llm.base import ChamadaFerramenta, RespostaLLM
from app.mensagens.fixas import MENSAGEM_LIMITE_FERRAMENTAS
from app.tools import turno_disponibilidade as turno
from app.tools.registry import ferramentas_disponiveis


ENTRADA = {"profissional_id": 1, "servico_id": 2, "dia": "2027-03-04"}
RESPOSTA = RespostaLLM("Resposta fictícia", (), "end_turn", 10, 10, 1, "fake", None)


def _pedir(nome="verificar_disponibilidade", entrada=ENTRADA):
    return replace(
        RESPOSTA,
        chamadas_ferramenta=(ChamadaFerramenta("toolu_teste", nome, entrada),),
        motivo_parada="tool_use",
    )


def _rodar(estado, cliente, monkeypatch, *, human_mode=False, catalogo=None):
    travada = SimpleNamespace(estado_conversa=estado, human_mode=human_mode, tenant_id="teste", coleta=Coleta())
    monkeypatch.setattr(turno, "_ler_catalogo", lambda _: catalogo or [])
    monkeypatch.setattr(turno, "_ler_agendamentos", lambda *_: [])
    monkeypatch.setattr(turno, "ler_campos_cadastro", lambda *_: [])
    return turno.consultar_no_turno(
        travada, "Texto fictício do paciente", "mensagem-teste",
        cliente=prazo_job.ClienteComPrazo(cliente), job_id=42,
    )


@pytest.mark.parametrize(
    "estado,instrucao",
    [
        ("idle", "Se faltarem profissional, serviço ou data"),
        ("coletando_info", "peça só o próximo dado necessário"),
        ("aguardando_confirmacao", "sem interferir na confirmação pendente"),
    ],
)
def test_prompt_por_estado_com_contexto_atual_e_versao_por_rodada(estado, instrucao, monkeypatch):
    pares = [{
        "profissional_id": 1, "profissional": "Profissional Fictício",
        "servico_id": 2, "servico": "Consulta", "fuso": "America/Sao_Paulo",
    }]
    cliente = Mock()
    cliente.completar.side_effect = [_pedir("ferramenta_inexistente"), RESPOSTA]
    with capture_logs() as logs:
        _rodar(estado, cliente, monkeypatch, catalogo=pares)

    primeira, segunda = (chamada.kwargs for chamada in cliente.completar.call_args_list)
    prompt = primeira["system"]
    assert instrucao in prompt
    assert segunda["system"] == prompt
    assert "Você é o agente da clínica" in prompt
    assert "Na primeira apresentação, diga que o atendimento é automatizado" in prompt
    assert "Não sugira outro canal de contato" in prompt

    permitidas = {f["name"] for f in primeira["ferramentas"]}
    conhecidas = {
        f["name"]
        for estado_autorizado in ("idle", "coletando_info", "aguardando_confirmacao")
        for f in ferramentas_disponiveis(SimpleNamespace(estado_conversa=estado_autorizado))
    }
    assert permitidas == {
        f["name"] for f in ferramentas_disponiveis(SimpleNamespace(estado_conversa=estado))
    }
    assert {nome for nome in conhecidas if nome in prompt} == permitidas

    catalogo, mensagem = primeira["mensagens"]
    assert catalogo["role"] == "user"
    dados = json.loads(catalogo["content"])
    contexto_estado = (
        {"campos_ja_coletados": [], "campos_cadastro": []}
        if estado == "coletando_info" else {"agendamentos_do_contato": []}
    )
    assert dados == {"hoje": date.fromisoformat(dados["hoje"]).isoformat(), "catalogo": pares, **contexto_estado}
    assert mensagem == {"role": "user", "content": "Texto fictício do paciente"}
    assert segunda["mensagens"][:2] == primeira["mensagens"]
    assert [item["role"] for item in segunda["mensagens"][2:]] == ["assistant", "user"]
    assert segunda["mensagens"][-1]["content"][0]["type"] == "tool_result"

    versao = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
    assert [(log["estado_conversa"], log["versao_prompt"]) for log in logs] == [
        (estado, versao), (estado, versao),
    ]


@pytest.mark.parametrize(
    "estado,nome,entrada",
    [
        ("idle", "propor_agendamento", {"profissional_id": 1, "servico_id": 2, "inicio": "2027-03-04T09:00:00-03:00"}),
        ("idle", "registrar_dados_paciente", {"nome": "Fictício"}),
        ("coletando_info", "propor_cancelamento", {"agendamento_id": 1}),
        ("coletando_info", "propor_remarcacao", {"agendamento_id": 1, "novo_inicio": "2027-03-04T09:00:00-03:00"}),
        ("aguardando_confirmacao", "registrar_dados_paciente", {"nome": "Fictício"}),
    ],
)
def test_nunca_expoe_ou_executa_ferramenta_de_outro_estado(estado, nome, entrada, monkeypatch):
    executar = Mock()
    monkeypatch.setattr(turno, "executar_ferramenta_agenda", executar)
    cliente = Mock()
    cliente.completar.side_effect = [_pedir(nome, entrada), RESPOSTA]

    _rodar(estado, cliente, monkeypatch)

    for chamada in cliente.completar.call_args_list:
        assert nome not in {f["name"] for f in chamada.kwargs["ferramentas"]}
    retorno = cliente.completar.call_args.kwargs["mensagens"][-1]["content"][0]
    assert retorno["is_error"]
    assert "chamada_rejeitada" in retorno["content"]
    executar.assert_not_called()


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
    oferta = Mock()
    monkeypatch.setattr(turno, "oferecer_handoff", oferta)
    cliente = Mock()
    cliente.completar.return_value = _pedir()

    with capture_logs() as logs:
        resposta = _rodar("idle", cliente, monkeypatch)

    assert resposta == MENSAGEM_LIMITE_FERRAMENTAS
    assert agenda.call_count == 3
    assert oferta.call_args.args[1] == "teto_rodadas"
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
