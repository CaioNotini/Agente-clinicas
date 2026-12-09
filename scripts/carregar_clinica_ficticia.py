"""Carrega a clinica ficticia no banco, com tenant fixo (tarefa 8.6).

Uso, na raiz do projeto, depois de `alembic upgrade head` e de
`python -m scripts.definir_senhas`:

    python -m scripts.carregar_clinica_ficticia

A avaliacao das duvidas administrativas (tarefa 8.9) e a ponta a ponta usam esta
clinica. Os dados vem de docs/fake_clinic/clinica.md e docs/fake_clinic/FAQ.md e
sao todos ficticios.

Dois passos:
1. A conta de administracao cria so a linha de clinicas (tenant_id, nome, ativo).
   A clinica e a raiz do tenant, e quem cria um tenant e o nosso time, nao a
   aplicacao.
2. A app_clinicas carrega o resto sob RLS, com app.tenant_id definido, o mesmo
   caminho de escrita da aplicacao. Nenhum grant muda.

Pode rodar de novo a qualquer momento: cada passo atualiza o que ja existe em vez
de duplicar. Linhas que nao estao mais nos dados abaixo nao sao apagadas.

O texto livre so traz o que nao tem tabela propria (ADR 0014): endereco, horario,
convenios, regras, especialidades e preco ficam nas tabelas e chegam ao agente
pela ficha (tarefa 8.7).
"""
import sys
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL

TENANT_FICTICIO = uuid.UUID("0f1c7a00-0000-4000-8000-000000000001")
NOME = "Clínica Fictícia"

CLINICA = {
    "endereco": "Rua Fictícia, 100, bairro fictício, Belo Horizonte, MG",
    "telefone": "(00) 0000-0000",
    "telefone_plantao": "(00) 0000-0001",
    "email": "contato@fictia.invalid",
}

# Antecedencia de 2 h a 60 dias e janela de 48 h. Cancelamento dentro da janela
# precisa da recepcao, por isso a politica 'handoff' (clinica.md, secoes 8 e 10)
REGRAS = {
    "antecedencia_minima_horas": 2,
    "antecedencia_maxima_dias": 60,
    "janela_cancelamento_horas": 48,
    "politica_cancelamento_fora_janela": "handoff",
}

# (dia_semana, inicio, fim), com 0 = segunda. Domingo fechado (clinica.md, secao 6)
HORARIOS = (
    *((dia, inicio, fim) for dia in range(4) for inicio, fim in (("08:00", "12:00"), ("13:30", "18:00"))),
    (4, "08:00", "12:00"),
    (4, "13:30", "17:00"),
    (5, "08:00", "12:00"),
)

CONVENIOS = ("Convênio Fictícia Saúde", "Plano Fictício Vida", "Convênio Modelo Med")

# (nome, especialidade) (clinica.md, secao 5.1)
PROFISSIONAIS = (
    ("Dra. Ana Fictícia", "Clínica Geral"),
    ("Dr. Bruno Fictícia", "Dermatologia"),
    ("Dra. Carla Fictícia", "Ortopedia"),
    ("Dr. Diego Fictícia", "Clínica Geral"),
)

# (nome, duracao_minutos, preco, tipo_preco). Consulta particular de R$ 250,00 em
# qualquer especialidade (clinica.md, secao 7), com a duracao da secao 5.1
SERVICOS = (
    ("Consulta de Clínica Geral", 30, "250.00", "fixo"),
    ("Consulta de Dermatologia", 40, "250.00", "fixo"),
    ("Consulta de Ortopedia", 40, "250.00", "fixo"),
)

# As 6 entradas do FAQ marcadas como texto livre em conhecimento_clinica (ADR 0014)
TEXTO_PERMITIDO = (
    (
        "Como remarcar a consulta",
        "Envie uma mensagem no WhatsApp da clínica com o dia e o horário desejados. "
        "O agente verifica a agenda e confirma a nova data.",
    ),
    (
        "Chegar antes do horário da consulta",
        "Chegue com antecedência para fazer o cadastro ou a atualização dos seus dados "
        "na recepção. Pacientes que chegam com atraso podem ter a consulta reagendada, "
        "conforme a agenda do dia.",
    ),
    (
        "Documentos para a consulta",
        "Leve documento de identidade com foto. Se a consulta for pelo convênio, leve "
        "também a carteirinha do convênio. Quando o convênio exigir, leve o pedido "
        "médico ou o encaminhamento.",
    ),
    (
        "Atendimento de emergência",
        "A clínica não atende emergências. Ela atende apenas consultas com hora marcada. "
        "Em caso de emergência, procure um serviço de pronto atendimento.",
    ),
    (
        "Falta sem aviso",
        "A clínica registra a falta. Em caso de dúvida, a recepção pode ajudar a "
        "encontrar outro horário.",
    ),
    (
        "Reembolso do convênio",
        "A clínica não faz reembolso nem intermedia o pedido junto ao convênio. Na "
        "consulta particular, a recepção entrega o recibo no dia, e o paciente pede o "
        "reembolso direto ao próprio plano.",
    ),
)

# Entrada bloqueada de teste: o marcador nunca pode aparecer no contexto (tarefa 8.7)
MARCADOR_BLOQUEADO = "MARCADOR-BLOQUEADO-8-6"
TEXTO_BLOQUEADO = (
    "Entrada bloqueada de teste",
    f"{MARCADOR_BLOQUEADO}: texto de teste com categoria bloqueado. Se ele aparecer "
    "no contexto do agente, o filtro por categoria falhou.",
)


class ErroCarga(Exception):
    """Estado do banco que impede a carga."""


def criar_clinica(conexao, tenant: uuid.UUID) -> None:
    """Passo 1, com a conta de administracao: so a linha de clinicas."""
    conexao.execute(
        text(
            "INSERT INTO clinicas (tenant_id, nome, ativo) VALUES (:t, :n, true) "
            "ON CONFLICT (tenant_id) DO NOTHING"
        ),
        {"t": str(tenant), "n": NOME},
    )


def _garantir(conexao, tabela: str, chave: dict, valores: dict) -> None:
    """Atualiza a linha da chave ou cria uma. Tabela e colunas vem das constantes acima."""
    params = {**chave, **valores}
    onde = " AND ".join(f"{coluna} = :{coluna}" for coluna in chave)
    definir = ", ".join(f"{coluna} = :{coluna}" for coluna in valores)
    if not conexao.execute(text(f"UPDATE {tabela} SET {definir} WHERE {onde}"), params).rowcount:
        colunas = ", ".join(params)
        marcas = ", ".join(f":{coluna}" for coluna in params)
        conexao.execute(text(f"INSERT INTO {tabela} ({colunas}) VALUES ({marcas})"), params)


def carregar_dados(conexao, tenant: uuid.UUID) -> None:
    """Passo 2, com a app_clinicas sob RLS. Precisa da clinica criada no passo 1."""
    conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
    t = {"tenant_id": str(tenant)}

    definir = ", ".join(f"{coluna} = :{coluna}" for coluna in CLINICA)
    if not conexao.execute(
        text(f"UPDATE clinicas SET {definir} WHERE tenant_id = :tenant_id"), {**t, **CLINICA}
    ).rowcount:
        raise ErroCarga("a clinica nao existe: o passo 1 precisa rodar antes")

    _garantir(conexao, "regras_agendamento", t, REGRAS)
    for ordem, (campo, obrigatorio) in enumerate(
        (("data_nascimento", True), ("convenio", False)), start=1
    ):
        _garantir(conexao, "campos_cadastro", {**t, "nome_campo": campo},
                  {"ordem": ordem, "obrigatorio": obrigatorio})
    for dia, inicio, fim in HORARIOS:
        _garantir(
            conexao, "horarios_funcionamento",
            {**t, "dia_semana": dia, "hora_inicio": inicio},
            {"hora_fim": fim, "ativo": True},
        )
    for nome in CONVENIOS:
        _garantir(conexao, "convenios", {**t, "nome": nome}, {"ativo": True})
    for nome, especialidade in PROFISSIONAIS:
        _garantir(
            conexao, "profissionais", {**t, "nome": nome},
            {"especialidade": especialidade, "ativo": True},
        )
    for nome, duracao, preco, tipo in SERVICOS:
        _garantir(
            conexao, "servicos", {**t, "nome": nome},
            {"duracao_minutos": duracao, "preco": preco, "tipo_preco": tipo, "ativo": True},
        )
    entradas = [(titulo, conteudo, "permitido") for titulo, conteudo in TEXTO_PERMITIDO]
    entradas.append((*TEXTO_BLOQUEADO, "bloqueado"))
    for titulo, conteudo, categoria in entradas:
        _garantir(
            conexao, "conhecimento_clinica", {**t, "titulo": titulo},
            {"conteudo": conteudo, "categoria": categoria, "ativo": True},
        )


def main() -> int:
    try:
        with create_engine(MIGRATION_DATABASE_URL).begin() as conexao:
            criar_clinica(conexao, TENANT_FICTICIO)
        with create_engine(DATABASE_URL).begin() as conexao:
            carregar_dados(conexao, TENANT_FICTICIO)
    except ErroCarga as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 1
    except DBAPIError as erro:
        # So o tipo: a mensagem do driver pode repetir trechos do comando
        print(f"erro de banco: {type(erro.orig).__name__}", file=sys.stderr)
        return 1
    print(f"clinica ficticia carregada: tenant {TENANT_FICTICIO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
