"""Restrições da 9.5 exercidas com a conta app_clinicas."""

from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.database import SessionLocal
from tests.cenarios_etapa5 import AGORA, agendamento_direto, limpar, semear


CONTATO = "(00) 90000-0950"
CONFIRMACAO = "aguardando_confirmacao"


@pytest.fixture
def cenario():
    clinicas = semear()
    try:
        for clinica in (clinicas["equipe"], clinicas["solo"]):
            clinica["agendamento"] = agendamento_direto(
                clinica["tenant"], clinica["prof"], clinica["serv"], CONTATO,
                AGORA, AGORA + timedelta(minutes=30),
            )
        yield clinicas["equipe"], clinicas["solo"]
    finally:
        limpar(clinicas)


@pytest.fixture
def conversa(cenario):
    equipe, _ = cenario
    with SessionLocal() as sessao:
        sessao.execute(
            text("SELECT set_config('app.tenant_id', :tenant, true)"), {"tenant": equipe["tenant"]},
        )
        conversa_id = sessao.execute(
            text(
                "INSERT INTO conversas (tenant_id, contato_telefone) "
                "VALUES (:tenant, :contato) RETURNING id"
            ),
            {"tenant": equipe["tenant"], "contato": CONTATO},
        ).scalar_one()
        yield sessao, conversa_id
        sessao.rollback()


def _atualizar(conversa, **campos):
    sessao, conversa_id = conversa
    atribuicoes = ", ".join(f"{campo} = :{campo}" for campo in campos)
    sessao.execute(
        text(f"UPDATE conversas SET {atribuicoes} WHERE id = :id"),
        {**campos, "id": conversa_id},
    )


def _acao(cenario, tipo):
    if tipo == "agendar":
        return {
            "acao_tipo": tipo, "acao_expira_em": AGORA, "acao_inicio": AGORA,
            "acao_profissional_id": cenario["prof"], "acao_servico_id": cenario["serv"],
        }
    acao = {
        "acao_tipo": tipo, "acao_agendamento_id": cenario["agendamento"], "acao_expira_em": AGORA,
    }
    if tipo == "remarcar":
        acao["acao_inicio"] = AGORA
    return acao


@pytest.mark.parametrize("tipo", ["agendar", "cancelar", "remarcar"])
def test_persiste_os_tres_tipos_de_agenda(cenario, conversa, tipo):
    equipe, _ = cenario
    _atualizar(conversa, estado_conversa=CONFIRMACAO, **_acao(equipe, tipo))
    sessao, conversa_id = conversa
    assert sessao.execute(
        text("SELECT acao_tipo FROM conversas WHERE id = :id"), {"id": conversa_id},
    ).scalar_one() == tipo


def test_persiste_oferta_de_cancelamento_com_fk_propria(cenario, conversa):
    equipe, _ = cenario
    _atualizar(
        conversa, estado_conversa=CONFIRMACAO, oferta_handoff_motivo="cancelamento_fora_janela",
        oferta_handoff_em=AGORA, oferta_handoff_agendamento_id=equipe["agendamento"],
    )
    sessao, conversa_id = conversa
    assert sessao.execute(
        text("SELECT acao_tipo, oferta_handoff_agendamento_id FROM conversas WHERE id = :id"),
        {"id": conversa_id},
    ).one() == (None, equipe["agendamento"])


def test_urgencia_pode_coexistir_com_acao_e_coleta(cenario, conversa):
    equipe, _ = cenario
    _atualizar(
        conversa, estado_conversa=CONFIRMACAO, oferta_handoff_motivo="urgencia",
        oferta_handoff_em=AGORA, coleta_paciente_nome="Paciente Fictício", **_acao(equipe, "agendar"),
    )
    sessao, conversa_id = conversa
    assert sessao.execute(
        text("SELECT acao_tipo, oferta_handoff_motivo FROM conversas WHERE id = :id"),
        {"id": conversa_id},
    ).one() == ("agendar", "urgencia")


@pytest.mark.parametrize(
    "campos,constraint",
    [
        ({"coleta_paciente_nome": "Paciente Fictício"}, "ck_conversas_coleta_estado"),
        ({"coleta_paciente_nascimento": AGORA.date()}, "ck_conversas_coleta_estado"),
        ({"coleta_convenio": "Convênio Fictício"}, "ck_conversas_coleta_estado"),
        ({"oferta_handoff_motivo": "urgencia", "oferta_handoff_em": AGORA},
         "ck_conversas_pendencia_em_confirmacao"),
        ({"estado_conversa": CONFIRMACAO, "oferta_handoff_motivo": "cancelamento_fora_janela",
          "oferta_handoff_em": AGORA}, "ck_conversas_oferta_campos"),
        ({"estado_conversa": CONFIRMACAO, "oferta_handoff_motivo": "configuracao_invalida",
          "oferta_handoff_em": AGORA}, "ck_conversas_oferta_motivo"),
        ({"estado_conversa": CONFIRMACAO, "acao_tipo": "agendar"}, "ck_conversas_acao_campos"),
    ],
)
def test_rejeita_combinacoes_invalidas_no_banco(conversa, campos, constraint):
    with pytest.raises(IntegrityError) as erro:
        _atualizar(conversa, **campos)
    assert erro.value.orig.diag.constraint_name == constraint


def test_oferta_comum_nao_coexiste_com_acao_de_agenda(cenario, conversa):
    equipe, _ = cenario
    with pytest.raises(IntegrityError) as erro:
        _atualizar(
            conversa, estado_conversa=CONFIRMACAO, oferta_handoff_motivo="sem_informacao",
            oferta_handoff_em=AGORA, **_acao(equipe, "cancelar"),
        )
    assert erro.value.orig.diag.constraint_name == "ck_conversas_oferta_coexistencia"


@pytest.mark.parametrize(
    "coluna,origem,acao,constraint",
    [
        ("acao_profissional_id", "prof", "agendar", "fk_conversas_acao_profissional"),
        ("acao_servico_id", "serv", "agendar", "fk_conversas_acao_servico"),
        ("acao_agendamento_id", "agendamento", "cancelar", "fk_conversas_acao_agendamento"),
        ("oferta_handoff_agendamento_id", "agendamento", None, "fk_conversas_oferta_agendamento"),
    ],
)
def test_rejeita_cada_referencia_a_outro_tenant(cenario, conversa, coluna, origem, acao, constraint):
    equipe, solo = cenario
    campos = _acao(equipe, acao) if acao else {
        "oferta_handoff_motivo": "cancelamento_fora_janela", "oferta_handoff_em": AGORA,
    }
    campos[coluna] = solo[origem]
    with pytest.raises(IntegrityError) as erro:
        _atualizar(conversa, estado_conversa=CONFIRMACAO, **campos)
    assert erro.value.orig.diag.constraint_name == constraint
