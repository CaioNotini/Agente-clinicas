"""Acao pendente, oferta de handoff e coleta da conversa (tarefa 9.5)."""

import sqlalchemy as sa
from alembic import op


revision = "37b6af09d105"
down_revision = "1df69e4c82ab"
branch_labels = None
depends_on = None

_COLUNAS_CONVERSA = (
    ("acao_tipo", sa.String(20)),
    ("acao_profissional_id", sa.Integer()),
    ("acao_servico_id", sa.Integer()),
    ("acao_inicio", sa.DateTime(timezone=True)),
    ("acao_agendamento_id", sa.Integer()),
    ("acao_expira_em", sa.DateTime(timezone=True)),
    ("oferta_handoff_motivo", sa.String(50)),
    ("oferta_handoff_em", sa.DateTime(timezone=True)),
    ("oferta_handoff_agendamento_id", sa.Integer()),
    ("coleta_paciente_nome", sa.String(200)),
    ("coleta_paciente_nascimento", sa.Date()),
    ("coleta_convenio", sa.String(200)),
)
_COLUNAS_AGENDAMENTO = (
    ("paciente_nome", sa.String(200)),
    ("paciente_nascimento", sa.Date()),
    ("paciente_convenio", sa.String(200)),
)
_FKS = (
    ("fk_conversas_acao_profissional", "acao_profissional_id", "profissionais"),
    ("fk_conversas_acao_servico", "acao_servico_id", "servicos"),
    ("fk_conversas_acao_agendamento", "acao_agendamento_id", "agendamentos"),
    ("fk_conversas_oferta_agendamento", "oferta_handoff_agendamento_id", "agendamentos"),
)
_CHECKS_CONVERSA = (
    (
        "ck_conversas_acao_tipo",
        """acao_tipo IN ('agendar',
            'cancelar',
            'remarcar')""",
    ),
    (
        "ck_conversas_acao_campos",
        """CASE acao_tipo
            WHEN 'agendar' THEN acao_profissional_id IS NOT NULL
            AND acao_servico_id IS NOT NULL
            AND acao_inicio IS NOT NULL
            AND acao_agendamento_id IS NULL
            AND acao_expira_em IS NOT NULL
            WHEN 'cancelar' THEN acao_profissional_id IS NULL
            AND acao_servico_id IS NULL
            AND acao_inicio IS NULL
            AND acao_agendamento_id IS NOT NULL
            AND acao_expira_em IS NOT NULL
            WHEN 'remarcar' THEN acao_profissional_id IS NULL
            AND acao_servico_id IS NULL
            AND acao_inicio IS NOT NULL
            AND acao_agendamento_id IS NOT NULL
            AND acao_expira_em IS NOT NULL
            ELSE acao_tipo IS NULL
            AND acao_profissional_id IS NULL
            AND acao_servico_id IS NULL
            AND acao_inicio IS NULL
            AND acao_agendamento_id IS NULL
            AND acao_expira_em IS NULL
        END""",
    ),
    (
        "ck_conversas_oferta_motivo",
        """oferta_handoff_motivo IN ('urgencia',
            'teto_rodadas',
            'cadastro_nao_configurado',
            'cancelamento_fora_janela',
            'clinico_bloqueado',
            'ambiguo_persistente',
            'sem_informacao')""",
    ),
    (
        "ck_conversas_oferta_campos",
        """(oferta_handoff_motivo IS NULL) = (oferta_handoff_em IS NULL)
        AND (oferta_handoff_agendamento_id IS NOT NULL) =
            (oferta_handoff_motivo IS NOT DISTINCT FROM 'cancelamento_fora_janela')""",
    ),
    (
        "ck_conversas_oferta_coexistencia",
        """oferta_handoff_motivo IS NULL OR oferta_handoff_motivo = 'urgencia' OR acao_tipo IS NULL""",
    ),
    (
        "ck_conversas_pendencia_em_confirmacao",
        """(acao_tipo IS NULL
            AND oferta_handoff_motivo IS NULL)
        OR estado_conversa = 'aguardando_confirmacao'""",
    ),
    (
        "ck_conversas_coleta_estado",
        """(coleta_paciente_nome IS NULL
            AND coleta_paciente_nascimento IS NULL
            AND coleta_convenio IS NULL)
        OR estado_conversa IN ('coletando_info',
            'aguardando_confirmacao')""",
    ),
)
_MOTIVOS = """'urgencia',
    'teto_rodadas',
    'cadastro_nao_configurado',
    'cancelamento_fora_janela',
    'clinico_bloqueado',
    'ambiguo_persistente',
    'sem_informacao',
    'configuracao_invalida'"""
_LEGADO = "cancelamento_fora_da_janela"


def _exigir_visao_completa(conexao, tabela):
    # O dono só ignora RLS se a tabela não usa FORCE. BYPASSRLS e superusuário
    # continuam vendo todas as linhas mesmo com FORCE.
    pode_ver = conexao.execute(
        sa.text(
            "SELECT r.rolsuper OR r.rolbypassrls OR NOT c.relrowsecurity OR "
            "(NOT c.relforcerowsecurity AND pg_has_role(c.relowner, 'USAGE')) "
            "FROM pg_class c JOIN pg_roles r ON r.rolname = current_user "
            "WHERE c.oid = to_regclass(:tabela)"
        ),
        {"tabela": tabela},
    ).scalar_one()
    if not pode_ver:
        raise RuntimeError(f"role da migration não enxerga todas as linhas de {tabela}")
    conexao.execute(sa.text("SET LOCAL row_security = off"))


def upgrade():
    conexao = op.get_bind()
    _exigir_visao_completa(conexao, "handoffs")
    # Impede mudança concorrente entre a validação, a contagem e a normalização.
    op.execute("LOCK TABLE handoffs IN SHARE ROW EXCLUSIVE MODE")
    desconhecidos = conexao.execute(
        sa.text(f"SELECT count(*) FROM handoffs WHERE motivo NOT IN ({_MOTIVOS}, :legado)"),
        {"legado": _LEGADO},
    ).scalar_one()
    if desconhecidos:
        raise RuntimeError(f"handoffs com motivo sem equivalência: {desconhecidos}")
    anteriores = conexao.execute(
        sa.text("SELECT count(*) FROM handoffs WHERE motivo = :legado"),
        {"legado": _LEGADO},
    ).scalar_one()
    normalizados = conexao.execute(
        sa.text("UPDATE handoffs SET motivo = 'cancelamento_fora_janela' WHERE motivo = :legado"),
        {"legado": _LEGADO},
    ).rowcount
    if normalizados != anteriores:
        raise RuntimeError(
            f"normalização de handoffs incompleta: esperados {anteriores}, alterados {normalizados}"
        )

    op.create_check_constraint("ck_handoffs_motivo", "handoffs", f"motivo IN ({_MOTIVOS})")
    for nome, tipo in _COLUNAS_CONVERSA:
        op.add_column("conversas", sa.Column(nome, tipo))
    for nome, coluna, tabela in _FKS:
        op.create_foreign_key(nome, "conversas", tabela, ["tenant_id", coluna], ["tenant_id", "id"])
    for nome, expressao in _CHECKS_CONVERSA:
        op.create_check_constraint(nome, "conversas", expressao)
    for nome, tipo in _COLUNAS_AGENDAMENTO:
        op.add_column("agendamentos", sa.Column(nome, tipo))


def downgrade():
    conexao = op.get_bind()
    _exigir_visao_completa(conexao, "conversas")
    # Impede novas pendências entre o UPDATE e a remoção do schema.
    op.execute("LOCK TABLE conversas IN ACCESS EXCLUSIVE MODE")
    valores_nulos = ", ".join(f"{nome} = NULL" for nome, _ in _COLUNAS_CONVERSA)
    op.execute(
        f"UPDATE conversas SET estado_conversa = 'idle', {valores_nulos} "
        "WHERE acao_tipo IS NOT NULL OR oferta_handoff_motivo IS NOT NULL"
    )
    for nome, _ in _CHECKS_CONVERSA:
        op.drop_constraint(nome, "conversas", type_="check")
    for nome, _, _ in _FKS:
        op.drop_constraint(nome, "conversas", type_="foreignkey")
    for nome, _ in reversed(_COLUNAS_CONVERSA):
        op.drop_column("conversas", nome)
    for nome, _ in reversed(_COLUNAS_AGENDAMENTO):
        op.drop_column("agendamentos", nome)
    # A grafia normalizada é preservada no downgrade.
    op.drop_constraint("ck_handoffs_motivo", "handoffs", type_="check")
