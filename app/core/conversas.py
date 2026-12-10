"""Lock por conversa com SELECT ... FOR UPDATE (etapa 4.2).

Impede que duas mensagens da mesma conversa, identificada por
(tenant_id, contato_telefone), sejam processadas ao mesmo tempo. A segunda
transacao que tentar travar a mesma linha espera ate a primeira liberar
(FOR UPDATE, sem SKIP nem NOWAIT), entao as mensagens sao processadas em serie,
sem sobreposicao. O lock nao garante a ordem de chegada entre workers. A ordem
vem da captura no worker (docs/decisions/0005-ordem-por-conversa.md), e o lock
fica como segunda barreira contra escritas concorrentes na mesma conversa.

Conta de banco: a conversa e dado especifico de clinica, e a role worker_jobs
so tem SELECT em conversas (ver docs/decisions/0002-contas-de-banco.md). Por
isso o lock roda em sessao app_clinicas (SessionLocal), sujeita ao RLS, com
app.tenant_id definido na propria transacao. Isso tambem prepara a tarefa 4.4.

Escopo da etapa 4.2: so o lock e o buscar-ou-criar da conversa. Qual transicao
de estado aplicar depende de classificacao de intencao e entra a partir da
etapa 7 (ver docs/decisions/0003-grafo-de-transicoes.md). Aqui a conversa nova
nasce no ESTADO_INICIAL e nenhuma aresta do grafo e decidida.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import text

from app.core.estados import ESTADO_INICIAL, validar_transicao
from app.db.database import SessionLocal

# Limite de espera pelo lock da conversa, em milissegundos. Uma segunda mensagem
# da mesma conversa espera a primeira liberar (FOR UPDATE que bloqueia), mas nao
# para sempre: passado este tempo a transacao recebe erro de lock_timeout e sai,
# em vez de prender a thread do worker. O valor fica bem abaixo do limite de
# orfao do worker (LIMITE_LOCK_SEGUNDOS = 300 s em app/jobs/worker.py): assim um
# esperante erra muito antes de o job em processing ser considerado orfao e
# recapturado, o que evitaria dois processamentos simultaneos da mesma conversa.
LOCK_TIMEOUT_MS = 5000


class ConversaNaoEncontrada(Exception):
    """A linha da conversa nao apareceu no SELECT ... FOR UPDATE apos o buscar-ou-criar."""


@dataclass(frozen=True)
class AcaoAgenda:
    tipo: str
    expira_em: datetime
    profissional_id: int | None = None
    servico_id: int | None = None
    inicio: datetime | None = None
    agendamento_id: int | None = None


@dataclass(frozen=True)
class OfertaHandoff:
    motivo: str
    em: datetime
    agendamento_id: int | None = None


@dataclass(frozen=True)
class Coleta:
    nome: str | None = None
    data_nascimento: date | None = None
    convenio: str | None = None


@dataclass
class ConversaTravada:
    """Conversa cuja linha esta travada pela transacao aberta no bloco."""

    id: int
    tenant_id: str
    contato_telefone: str
    estado_conversa: str
    # Lido com a linha travada. Com human_mode, so a urgencia e verificada (tarefa 7.5)
    human_mode: bool
    # Sessao da transacao que segura o lock. Efeitos de clinica e a conclusao do job
    # (ADR 0008) usam esta sessao, para serem confirmados ou desfeitos juntos.
    session: object = field(default=None, repr=False, compare=False)
    acao: AcaoAgenda | None = field(default=None, repr=False)
    oferta: OfertaHandoff | None = field(default=None, repr=False)
    coleta: Coleta = field(default_factory=Coleta, repr=False)


def gravar_estado(travada, estado, *, acao=None, oferta=None, coleta=Coleta()):
    """Persiste o estado e toda a pendência na linha que a transação já travou."""
    mudanca_estado = ""
    if estado != travada.estado_conversa:
        validar_transicao(travada.estado_conversa, estado)
        mudanca_estado = "estado_conversa = :estado, "
    resultado = travada.session.execute(
        text(
            f"UPDATE conversas SET {mudanca_estado}atualizada_em = now(), "
            "acao_tipo = :tipo, acao_profissional_id = :prof, acao_servico_id = :serv, "
            "acao_inicio = :inicio, acao_agendamento_id = :agenda, acao_expira_em = :expira, "
            "oferta_handoff_motivo = :motivo, oferta_handoff_em = :ofertado, "
            "oferta_handoff_agendamento_id = :agenda_handoff, coleta_paciente_nome = :nome, "
            "coleta_paciente_nascimento = :nascimento, coleta_convenio = :convenio "
            "WHERE id = :id AND tenant_id = :tenant AND contato_telefone = :contato"
        ),
        {
            "estado": estado, "id": travada.id, "tenant": travada.tenant_id,
            "contato": travada.contato_telefone,
            "tipo": acao.tipo if acao else None,
            "prof": acao.profissional_id if acao else None,
            "serv": acao.servico_id if acao else None,
            "inicio": acao.inicio if acao else None,
            "agenda": acao.agendamento_id if acao else None,
            "expira": acao.expira_em if acao else None,
            "motivo": oferta.motivo if oferta else None,
            "ofertado": oferta.em if oferta else None,
            "agenda_handoff": oferta.agendamento_id if oferta else None,
            "nome": coleta.nome, "nascimento": coleta.data_nascimento, "convenio": coleta.convenio,
        },
    )
    if resultado.rowcount != 1:
        raise ConversaNaoEncontrada("conversa travada não encontrada para atualização")
    travada.estado_conversa, travada.acao, travada.oferta, travada.coleta = estado, acao, oferta, coleta


@contextmanager
def conversa_travada(
    tenant_id,
    contato_telefone,
    session_factory=SessionLocal,
    lock_timeout_ms=LOCK_TIMEOUT_MS,
):
    """Trava a linha da conversa (tenant_id, contato_telefone) ate o fim do bloco.

    Abre uma transacao app_clinicas, define app.tenant_id, garante que a conversa
    existe (buscar-ou-criar) e trava a linha com SELECT ... FOR UPDATE. O lock e a
    transacao duram enquanto o bloco with estiver aberto: uma segunda chamada para
    a mesma conversa espera neste ponto ate a primeira sair e liberar o lock.

    Ao sair do bloco sem erro, faz commit; em excecao, faz rollback. A sessao e
    sempre fechada.
    """
    tenant_id = str(tenant_id)
    session = session_factory()
    try:
        # Tenant definido so para esta transacao (is_local=true), como a aplicacao faria
        session.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": tenant_id},
        )

        # Limite de espera pelo lock, so para esta transacao (is_local=true). Se o
        # FOR UPDATE abaixo esperar mais que isto, o Postgres cancela com erro de
        # lock_timeout, a transacao faz rollback e a thread e liberada.
        session.execute(
            text("SELECT set_config('lock_timeout', :ms, true)"),
            {"ms": str(lock_timeout_ms)},
        )

        # Buscar-ou-criar sem corrida: se outra transacao ja criou a conversa, o
        # ON CONFLICT nao sobrescreve nada. A unicidade e (tenant_id, contato_telefone).
        session.execute(
            text(
                "INSERT INTO conversas (tenant_id, contato_telefone, estado_conversa) "
                "VALUES (:t, :tel, :estado) "
                "ON CONFLICT (tenant_id, contato_telefone) DO NOTHING"
            ),
            {"t": tenant_id, "tel": contato_telefone, "estado": ESTADO_INICIAL},
        )

        # Trava a linha. FOR UPDATE sem SKIP/NOWAIT: a segunda transacao espera aqui.
        linha = session.execute(
            text(
                "SELECT id, tenant_id, contato_telefone, estado_conversa, human_mode, "
                "acao_tipo, acao_expira_em, acao_profissional_id, acao_servico_id, acao_inicio, "
                "acao_agendamento_id, oferta_handoff_motivo, oferta_handoff_em, "
                "oferta_handoff_agendamento_id, coleta_paciente_nome, coleta_paciente_nascimento, "
                "coleta_convenio "
                "FROM conversas "
                "WHERE tenant_id = :t AND contato_telefone = :tel "
                "FOR UPDATE"
            ),
            {"t": tenant_id, "tel": contato_telefone},
        ).first()
        if linha is None:
            # Nao deveria ocorrer apos o INSERT ... ON CONFLICT. Sem a linha nao ha
            # lock, entao o processamento nao pode seguir.
            raise ConversaNaoEncontrada(
                "conversa nao encontrada apos buscar-ou-criar, para o tenant da sessao"
            )

        travada = ConversaTravada(
            id=linha.id,
            tenant_id=str(linha.tenant_id),
            contato_telefone=linha.contato_telefone,
            estado_conversa=linha.estado_conversa,
            human_mode=linha.human_mode,
            session=session,
            acao=AcaoAgenda(
                linha.acao_tipo, linha.acao_expira_em, linha.acao_profissional_id,
                linha.acao_servico_id, linha.acao_inicio, linha.acao_agendamento_id,
            ) if linha.acao_tipo else None,
            oferta=OfertaHandoff(
                linha.oferta_handoff_motivo, linha.oferta_handoff_em, linha.oferta_handoff_agendamento_id,
            ) if linha.oferta_handoff_motivo else None,
            coleta=Coleta(
                linha.coleta_paciente_nome, linha.coleta_paciente_nascimento, linha.coleta_convenio,
            ),
        )

        yield travada

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
