"""Configuracao de cadastro, destinatario por profissional e antecedencia."""
from alembic import op
import sqlalchemy as sa

revision = "1df69e4c82ab"
down_revision = "f6c2d8a4b917"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "clinicas",
        sa.Column(
            "atende_menores", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column("profissionais", sa.Column("telefone_handoff", sa.String(20)))
    op.add_column(
        "regras_agendamento",
        sa.Column(
            "politica_fora_antecedencia",
            sa.String(20),
            nullable=False,
            server_default="recusar",
        ),
    )
    op.create_check_constraint(
        "ck_regras_fora_antecedencia",
        "regras_agendamento",
        "politica_fora_antecedencia IN ('recusar', 'handoff', 'agendar')",
    )
    op.create_table(
        "campos_cadastro",
        sa.Column(
            "tenant_id",
            sa.UUID(),
            sa.ForeignKey("clinicas.tenant_id"),
            primary_key=True,
        ),
        sa.Column("nome_campo", sa.String(20), primary_key=True),
        sa.Column("ordem", sa.Integer(), nullable=False),
        sa.Column("obrigatorio", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "nome_campo IN ('data_nascimento', 'convenio')", name="ck_cadastro_campo"
        ),
        sa.CheckConstraint("ordem IN (1, 2)", name="ck_cadastro_ordem"),
        sa.UniqueConstraint("tenant_id", "ordem", name="uq_cadastro_ordem"),
    )
    op.execute("ALTER TABLE campos_cadastro ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE campos_cadastro FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY isolamento_tenant ON campos_cadastro "
        "USING (tenant_id = current_setting('app.tenant_id')::uuid) "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id')::uuid)"
    )


def downgrade():
    op.drop_table("campos_cadastro")
    op.drop_column("regras_agendamento", "politica_fora_antecedencia")
    op.drop_column("profissionais", "telefone_handoff")
    op.drop_column("clinicas", "atende_menores")
