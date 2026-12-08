"""Ficha estruturada da clinica (tarefa 8.7, ADR 0014).

O dado tabular da clinica chega ao agente por esta ficha, montada pelo codigo a
partir das tabelas, nunca por texto livre. A leitura e a formatacao ficam
separadas: ler_ficha so consulta o banco, e formatar_ficha e pura e deterministica,
para o bloco ser igual em toda chamada da mesma clinica e caber no prompt caching
(ADR 0015).

ler_ficha recebe a sessao ja aberta, com app.tenant_id definido na transacao, como
a AgendaPropria. A policy restringe as linhas ao tenant da sessao, e o filtro
explicito de tenant_id e a segunda barreira (ADR 0002). So entram itens ativos.
"""
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from typing import Optional

from sqlalchemy import text

# Filtro explicito de tenant, segunda barreira alem da policy (ADR 0002)
_DO_TENANT = "tenant_id = current_setting('app.tenant_id')::uuid"

# 0 = segunda, igual a horarios_funcionamento e ao weekday() do Python
DIAS = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)


@dataclass(frozen=True)
class Faixa:
    dia_semana: int
    inicio: time
    fim: time


@dataclass(frozen=True)
class Servico:
    nome: str
    duracao_minutos: Optional[int]
    preco: Optional[Decimal]
    tipo_preco: Optional[str]


@dataclass(frozen=True)
class Regras:
    antecedencia_minima_horas: Optional[int]
    antecedencia_maxima_dias: Optional[int]
    janela_cancelamento_horas: Optional[int]
    politica_cancelamento_fora_janela: str


@dataclass(frozen=True)
class DadosFicha:
    nome: str
    endereco: Optional[str]
    horarios: tuple[Faixa, ...]
    convenios: tuple[str, ...]
    # (nome, especialidade), com a especialidade opcional
    profissionais: tuple[tuple[str, Optional[str]], ...]
    servicos: tuple[Servico, ...]
    regras: Optional[Regras]


def ler_ficha(session) -> DadosFicha:
    """Le os dados da ficha do tenant da sessao. Levanta erro se a clinica nao existe."""
    clinica = session.execute(
        text(f"SELECT nome, endereco FROM clinicas WHERE {_DO_TENANT}")
    ).one()
    horarios = session.execute(
        text(
            "SELECT dia_semana, hora_inicio, hora_fim FROM horarios_funcionamento "
            f"WHERE ativo AND {_DO_TENANT} ORDER BY dia_semana, hora_inicio"
        )
    )
    convenios = session.execute(
        text(f"SELECT nome FROM convenios WHERE ativo AND {_DO_TENANT} ORDER BY nome")
    )
    # ativo nulo conta como ativo, como o default da coluna (igual a AgendaPropria)
    profissionais = session.execute(
        text(
            "SELECT nome, especialidade FROM profissionais "
            f"WHERE ativo IS NOT FALSE AND {_DO_TENANT} ORDER BY nome, id"
        )
    )
    servicos = session.execute(
        text(
            "SELECT nome, duracao_minutos, preco, tipo_preco FROM servicos "
            f"WHERE ativo IS NOT FALSE AND {_DO_TENANT} ORDER BY nome, id"
        )
    )
    regras = session.execute(
        text(
            "SELECT antecedencia_minima_horas, antecedencia_maxima_dias, "
            "janela_cancelamento_horas, politica_cancelamento_fora_janela "
            f"FROM regras_agendamento WHERE {_DO_TENANT}"
        )
    ).one_or_none()
    return DadosFicha(
        nome=clinica.nome,
        endereco=clinica.endereco,
        horarios=tuple(Faixa(*linha) for linha in horarios),
        convenios=tuple(linha.nome for linha in convenios),
        profissionais=tuple(
            (linha.nome, linha.especialidade) for linha in profissionais
        ),
        servicos=tuple(Servico(*linha) for linha in servicos),
        regras=Regras(*regras) if regras is not None else None,
    )


def _hora(valor: time) -> str:
    return valor.strftime("%H:%M")


def _reais(valor: Decimal) -> str:
    """R$ no formato brasileiro: 1.250,00."""
    numero = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {numero}"


def _preco(servico: Servico) -> Optional[str]:
    if servico.tipo_preco == "sob_avaliacao":
        return "valor definido após avaliação"
    if servico.preco is None:
        return None
    if servico.preco == 0:
        return "sem custo"
    if servico.tipo_preco == "a_partir_de":
        return f"a partir de {_reais(servico.preco)}"
    return _reais(servico.preco)


def _linhas_horario(horarios: tuple[Faixa, ...]) -> list[str]:
    # Sem nenhuma faixa, a ficha nao fala de horario: "fechado" seria inventado
    if not horarios:
        return []
    linhas = ["Horário de funcionamento:"]
    for dia, nome in enumerate(DIAS):
        faixas = [
            f"das {_hora(f.inicio)} às {_hora(f.fim)}"
            for f in horarios
            if f.dia_semana == dia
        ]
        linhas.append(f"- {nome}: {' e '.join(faixas) if faixas else 'fechado'}")
    return linhas


def _linhas_regras(regras: Optional[Regras]) -> list[str]:
    if regras is None:
        return []
    itens = []
    if regras.antecedencia_minima_horas is not None:
        itens.append(
            f"- O agendamento precisa ser feito com pelo menos "
            f"{regras.antecedencia_minima_horas} horas de antecedência."
        )
    if regras.antecedencia_maxima_dias is not None:
        itens.append(
            f"- É possível agendar com até {regras.antecedencia_maxima_dias} dias de antecedência."
        )
    janela = regras.janela_cancelamento_horas
    if janela is not None:
        itens.append(
            f"- O cancelamento deve ser feito com pelo menos {janela} horas de antecedência."
        )
        if regras.politica_cancelamento_fora_janela == "handoff":
            itens.append(
                f"- Cancelamento com menos de {janela} horas de antecedência precisa da "
                "confirmação de uma pessoa da clínica."
            )
        elif regras.politica_cancelamento_fora_janela == "aceitar_e_marcar":
            itens.append(
                f"- Cancelamento com menos de {janela} horas de antecedência é aceito e "
                "fica registrado como fora do prazo."
            )
    return ["Regras de agendamento e cancelamento:", *itens] if itens else []


def _linhas_servicos(servicos: tuple[Servico, ...]) -> list[str]:
    linhas = ["Serviços:"]
    for servico in servicos:
        partes = []
        if servico.duracao_minutos is not None:
            partes.append(f"{servico.duracao_minutos} minutos")
        preco = _preco(servico)
        if preco is not None:
            partes.append(preco)
        linhas.append(
            f"- {servico.nome}: {', '.join(partes)}" if partes else f"- {servico.nome}"
        )
    return linhas


def _secoes_ficha(dados: DadosFicha) -> list[tuple[str, list[str]]]:
    """(id, linhas) de cada secao presente, na ordem fixa do bloco (P-068).

    So entram secoes com dado, igual ao texto da ficha: item sem dado fica de fora,
    para o agente nao ver valor inventado nem citar um id de algo que nao existe. Os
    ids sao grossos, um por secao presente, e estaveis para o mesmo dado.
    """
    secoes: list[tuple[str, list[str]]] = [("nome", [f"Nome: {dados.nome}"])]
    if dados.endereco:
        secoes.append(("endereco", [f"Endereço: {dados.endereco}"]))
    horario = _linhas_horario(dados.horarios)
    if horario:
        secoes.append(("horarios", horario))
    if dados.convenios:
        secoes.append(("convenios", [f"Convênios aceitos: {', '.join(dados.convenios)}"]))
    especialidades = sorted({esp for _, esp in dados.profissionais if esp})
    if especialidades:
        secoes.append(("especialidades", [f"Especialidades: {', '.join(especialidades)}"]))
    if dados.profissionais:
        secoes.append(
            (
                "profissionais",
                [
                    "Profissionais:",
                    *[
                        f"- {nome} ({esp})" if esp else f"- {nome}"
                        for nome, esp in dados.profissionais
                    ],
                ],
            )
        )
    if dados.servicos:
        secoes.append(("servicos", _linhas_servicos(dados.servicos)))
    regras = _linhas_regras(dados.regras)
    if regras:
        secoes.append(("regras", regras))
    return secoes


def ids_ficha(dados: DadosFicha) -> list[str]:
    """IDs das secoes presentes da ficha, na ordem do bloco (P-068)."""
    return [secao_id for secao_id, _ in _secoes_ficha(dados)]


def formatar_ficha(dados: DadosFicha) -> str:
    """Texto da ficha, com um marcador [id] por secao presente (P-068).

    O marcador fica so na primeira linha de cada secao, para o modelo citar o item
    em fatos_usados. Item sem dado fica de fora, para o agente nao ver valor inventado.
    """
    linhas = ["Ficha da clínica"]
    for secao_id, secao_linhas in _secoes_ficha(dados):
        primeira, *resto = secao_linhas
        linhas += [f"[{secao_id}] {primeira}", *resto]
    return "\n".join(linhas)
