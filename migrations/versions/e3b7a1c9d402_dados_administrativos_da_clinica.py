"""dados administrativos da clinica

Revision ID: e3b7a1c9d402
Revises: a5587f532a88
Create Date: 2026-12-02

Tarefa 8.5, ADR 0014. Cria o lugar de cada dado administrativo que a ficha da
clinica vai mostrar (tarefa 8.7):
- horarios_funcionamento: faixas de horario da clinica por dia da semana, com
  dia_semana 0 = segunda e 6 = domingo, a mesma convencao de horarios_trabalho e
  do weekday() do Python. Mais de uma faixa no mesmo dia e permitida (almoco).
  Faixas ativas sobrepostas da mesma clinica no mesmo dia sao recusadas por EXCLUDE.
  O intervalo e semiaberto, entao faixas encostadas (8h-12h e 12h-18h) passam.
  Nao existe range de time nativo, por isso o tipo faixa_horaria.
- convenios: convenios aceitos, um nome por clinica.
- clinicas.endereco: o endereco e um valor so, usado tambem nos lembretes.
- servicos.preco passa de Float para Numeric(10,2), arredondado em 2 casas.
  servicos.tipo_preco diz como ler o preco: 'fixo' e 'a_partir_de' exigem preco,
  'sob_avaliacao' e tipo nulo exigem preco nulo. Preco ja gravado vira 'fixo'.

As tabelas novas recebem RLS, FORCE e a policy isolamento_tenant (regra 20). Os
grants da app_clinicas vem da ALTER DEFAULT PRIVILEGES da migration 21bc40ab245c.
Nenhum grant explicito aqui.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3b7a1c9d402'
down_revision: Union[str, Sequence[str], None] = 'a5587f532a88'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABELAS_NOVAS = ("horarios_funcionamento", "convenios")


def _isolar(tabela: str) -> None:
    """RLS, FORCE e policy isolamento_tenant, como nas demais tabelas (e69c546938b3)."""
    op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {tabela} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY isolamento_tenant ON {tabela} "
        "USING (tenant_id = current_setting('app.tenant_id')::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)"
    )


def upgrade() -> None:
    # btree_gist ja existe desde a b131d6ee6471. Repetido aqui de forma idempotente
    # porque a EXCLUDE abaixo depende dele para tenant_id e dia_semana.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("CREATE TYPE faixa_horaria AS RANGE (subtype = time)")

    op.create_table(
        'horarios_funcionamento',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('dia_semana', sa.Integer(), nullable=False),
        sa.Column('hora_inicio', sa.Time(), nullable=False),
        sa.Column('hora_fim', sa.Time(), nullable=False),
        sa.Column('ativo', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('criada_em', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['clinicas.tenant_id']),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint('dia_semana BETWEEN 0 AND 6', name='ck_horarios_funcionamento_dia'),
        sa.CheckConstraint('hora_fim > hora_inicio', name='ck_horarios_funcionamento_intervalo'),
    )
    op.create_index(
        'idx_horarios_funcionamento_tenant', 'horarios_funcionamento', ['tenant_id'], unique=False
    )
    # Criada por SQL porque o Alembic nao gera EXCLUDE por autogenerate
    op.execute(
        "ALTER TABLE horarios_funcionamento ADD CONSTRAINT ex_horarios_funcionamento_sobreposicao "
        "EXCLUDE USING gist ("
        "tenant_id WITH =, dia_semana WITH =, faixa_horaria(hora_inicio, hora_fim) WITH &&"
        ") WHERE (ativo)"
    )

    op.create_table(
        'convenios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('nome', sa.String(length=200), nullable=False),
        sa.Column('ativo', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('criada_em', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['clinicas.tenant_id']),
        sa.PrimaryKeyConstraint('id'),
        # O indice da UNIQUE comeca por tenant_id e ja serve a consulta por clinica
        sa.UniqueConstraint('tenant_id', 'nome', name='uq_convenios_tenant_nome'),
    )

    for tabela in TABELAS_NOVAS:
        _isolar(tabela)

    op.add_column('clinicas', sa.Column('endereco', sa.String(length=300), nullable=True))

    op.alter_column(
        'servicos', 'preco',
        type_=sa.Numeric(10, 2),
        existing_type=sa.Float(),
        existing_nullable=True,
        postgresql_using='round(preco::numeric, 2)',
    )
    op.add_column('servicos', sa.Column('tipo_preco', sa.String(length=20), nullable=True))
    op.execute("UPDATE servicos SET tipo_preco = 'fixo' WHERE preco IS NOT NULL")
    op.create_check_constraint(
        'ck_servicos_preco_nao_negativo', 'servicos', 'preco >= 0'
    )
    op.create_check_constraint(
        'ck_servicos_tipo_preco',
        'servicos',
        # CASE e nao OR: com tipo_preco nulo, "tipo_preco IN (...)" vale NULL, e um
        # CHECK que vale NULL deixa a linha passar.
        "CASE WHEN tipo_preco IS NULL THEN preco IS NULL "
        "WHEN tipo_preco IN ('fixo', 'a_partir_de') THEN preco IS NOT NULL "
        "WHEN tipo_preco = 'sob_avaliacao' THEN preco IS NULL "
        "ELSE false END",
    )


def downgrade() -> None:
    op.drop_constraint('ck_servicos_tipo_preco', 'servicos', type_='check')
    op.drop_constraint('ck_servicos_preco_nao_negativo', 'servicos', type_='check')
    op.drop_column('servicos', 'tipo_preco')
    op.alter_column(
        'servicos', 'preco',
        type_=sa.Float(),
        existing_type=sa.Numeric(10, 2),
        existing_nullable=True,
        postgresql_using='preco::double precision',
    )
    op.drop_column('clinicas', 'endereco')

    for tabela in TABELAS_NOVAS:
        op.execute(f"DROP POLICY IF EXISTS isolamento_tenant ON {tabela}")
    op.drop_table('convenios')
    op.drop_index('idx_horarios_funcionamento_tenant', table_name='horarios_funcionamento')
    op.drop_table('horarios_funcionamento')
    op.execute("DROP TYPE faixa_horaria")
    # btree_gist fica: a EXCLUDE de agendamentos continua usando
