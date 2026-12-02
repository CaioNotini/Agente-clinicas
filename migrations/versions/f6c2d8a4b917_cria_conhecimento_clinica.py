"""cria conhecimento_clinica

Revision ID: f6c2d8a4b917
Revises: e3b7a1c9d402
Create Date: 2026-12-02

Tarefa 8.6, ADR 0015. Texto livre da clinica, uma linha por entrada, que vai
inteiro no contexto quando a categoria e 'permitido' (tarefa 8.7):
- categoria e obrigatoria e sem default: 'permitido' ou 'bloqueado' e decidido
  por quem carrega o texto, nunca assumido (revisao de 2026-12-01 do ADR 0014).
- ativo diz so se o conteudo aprovado esta em uso. Nao ha estado de revisao
  aqui: ele fica num registro separado, na etapa 14 (ADR 0014).
- UNIQUE (tenant_id, titulo): o titulo identifica a entrada dentro da clinica, e
  a carga da clinica ficticia usa essa chave para ser idempotente.
- Uma coluna embedding pode entrar depois por migration, sem reestruturar a tabela.

RLS, FORCE e a policy isolamento_tenant, como as demais tabelas (regra 20). Os
grants da app_clinicas vem da ALTER DEFAULT PRIVILEGES da migration 21bc40ab245c.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f6c2d8a4b917'
down_revision: Union[str, Sequence[str], None] = 'e3b7a1c9d402'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'conhecimento_clinica',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tenant_id', sa.UUID(), nullable=False),
        sa.Column('titulo', sa.String(length=200), nullable=False),
        sa.Column('conteudo', sa.Text(), nullable=False),
        sa.Column('categoria', sa.String(length=20), nullable=False),
        sa.Column('ativo', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('criada_em', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['clinicas.tenant_id']),
        sa.PrimaryKeyConstraint('id'),
        sa.CheckConstraint(
            "categoria IN ('permitido', 'bloqueado')", name='ck_conhecimento_clinica_categoria'
        ),
        # O indice da UNIQUE comeca por tenant_id e ja serve a consulta por clinica
        sa.UniqueConstraint('tenant_id', 'titulo', name='uq_conhecimento_clinica_tenant_titulo'),
    )
    op.execute("ALTER TABLE conhecimento_clinica ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE conhecimento_clinica FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY isolamento_tenant ON conhecimento_clinica "
        "USING (tenant_id = current_setting('app.tenant_id')::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS isolamento_tenant ON conhecimento_clinica")
    op.drop_table('conhecimento_clinica')
