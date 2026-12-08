"""Formatacao da ficha da clinica (tarefa 8.7). Funcao pura, sem banco."""
from dataclasses import replace
from datetime import time
from decimal import Decimal

import pytest

from app.conhecimento.ficha import (
    DadosFicha,
    Faixa,
    Regras,
    Servico,
    formatar_ficha,
    ids_ficha,
)

COMPLETA = DadosFicha(
    nome="Clínica Teste",
    endereco="Rua Teste, 1",
    horarios=(
        Faixa(0, time(8), time(12)),
        Faixa(0, time(13, 30), time(18)),
        Faixa(5, time(8), time(12)),
    ),
    convenios=("Convênio A", "Convênio B"),
    profissionais=(("Dra. Ana", "Dermatologia"), ("Dr. Beto", "Clínica Geral"), ("Dr. Caio", None)),
    servicos=(Servico("Consulta", 30, Decimal("250.00"), "fixo"),),
    regras=Regras(2, 60, 48, "handoff"),
)

VAZIA = DadosFicha(
    nome="Clínica Vazia", endereco=None, horarios=(), convenios=(),
    profissionais=(), servicos=(), regras=None,
)


def test_ficha_completa():
    assert formatar_ficha(COMPLETA) == "\n".join(
        [
            "Ficha da clínica",
            "[nome] Nome: Clínica Teste",
            "[endereco] Endereço: Rua Teste, 1",
            "[horarios] Horário de funcionamento:",
            "- segunda-feira: das 08:00 às 12:00 e das 13:30 às 18:00",
            "- terça-feira: fechado",
            "- quarta-feira: fechado",
            "- quinta-feira: fechado",
            "- sexta-feira: fechado",
            "- sábado: das 08:00 às 12:00",
            "- domingo: fechado",
            "[convenios] Convênios aceitos: Convênio A, Convênio B",
            "[especialidades] Especialidades: Clínica Geral, Dermatologia",
            "[profissionais] Profissionais:",
            "- Dra. Ana (Dermatologia)",
            "- Dr. Beto (Clínica Geral)",
            "- Dr. Caio",
            "[servicos] Serviços:",
            "- Consulta: 30 minutos, R$ 250,00",
            "[regras] Regras de agendamento e cancelamento:",
            "- O agendamento precisa ser feito com pelo menos 2 horas de antecedência.",
            "- É possível agendar com até 60 dias de antecedência.",
            "- O cancelamento deve ser feito com pelo menos 48 horas de antecedência.",
            "- Cancelamento com menos de 48 horas de antecedência precisa da confirmação "
            "de uma pessoa da clínica.",
        ]
    )


def test_ficha_sem_dados_nao_inventa_item():
    """Sem horario cadastrado a ficha nao diz 'fechado': ela nao fala de horario."""
    assert formatar_ficha(VAZIA) == "Ficha da clínica\n[nome] Nome: Clínica Vazia"


def test_ids_das_secoes_presentes():
    """Um id por secao presente, na ordem do bloco (P-068)."""
    assert ids_ficha(COMPLETA) == [
        "nome", "endereco", "horarios", "convenios",
        "especialidades", "profissionais", "servicos", "regras",
    ]


def test_id_so_das_secoes_com_dado():
    """Secao sem dado nao gera id, para o modelo nao citar algo que nao existe."""
    assert ids_ficha(VAZIA) == ["nome"]


def test_ficha_e_deterministica():
    """O mesmo dado gera o mesmo texto, condicao do prompt caching (ADR 0015)."""
    assert formatar_ficha(COMPLETA) == formatar_ficha(replace(COMPLETA))


@pytest.mark.parametrize(
    "preco, tipo, esperado",
    [
        (Decimal("250.00"), "fixo", "- Consulta: 30 minutos, R$ 250,00"),
        (Decimal("1250.50"), "fixo", "- Consulta: 30 minutos, R$ 1.250,50"),
        (Decimal("180.00"), "a_partir_de", "- Consulta: 30 minutos, a partir de R$ 180,00"),
        (None, "sob_avaliacao", "- Consulta: 30 minutos, valor definido após avaliação"),
        (Decimal("0.00"), "fixo", "- Consulta: 30 minutos, sem custo"),
        (None, None, "- Consulta: 30 minutos"),
    ],
)
def test_preco_de_cada_tipo(preco, tipo, esperado):
    dados = replace(VAZIA, servicos=(Servico("Consulta", 30, preco, tipo),))
    assert formatar_ficha(dados).splitlines()[-1] == esperado


def test_servico_sem_duracao_nem_preco_mostra_so_o_nome():
    dados = replace(VAZIA, servicos=(Servico("Retorno", None, None, None),))
    assert formatar_ficha(dados).splitlines()[-1] == "- Retorno"


def test_politica_aceitar_e_marcar():
    dados = replace(VAZIA, regras=Regras(None, None, 24, "aceitar_e_marcar"))
    assert formatar_ficha(dados).splitlines()[-1] == (
        "- Cancelamento com menos de 24 horas de antecedência é aceito e fica registrado "
        "como fora do prazo."
    )


def test_regras_sem_valores_nao_geram_secao():
    dados = replace(VAZIA, regras=Regras(None, None, None, "handoff"))
    assert "Regras" not in formatar_ficha(dados)


def test_regra_zero_aparece():
    """Zero e um valor da clinica, diferente de nao informado."""
    dados = replace(VAZIA, regras=Regras(0, None, None, "handoff"))
    assert "pelo menos 0 horas" in formatar_ficha(dados)
