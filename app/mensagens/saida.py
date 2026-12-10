"""Registro das mensagens que saem para o paciente (tarefa 7.5).

Ate a etapa 17 nao ha envio real pelo worker. "Sair" e gravar a mensagem em
mensagens com direcao saida, na mesma transacao da conclusao do job. A entrega
pelo canal entra na etapa 17, como job de envio gravado na mesma transacao (padrao
outbox), conforme a revisao de 2026-12-01 do ADR 0008.

O id da saida e deterministico, derivado do tenant, da mensagem de entrada e do
tipo da saida. A chave primaria de mensagens garante no maximo uma saida de cada
tipo por mensagem recebida, mesmo que a mesma mensagem seja processada de novo.
O tipo entra no id porque uma mesma entrada pode gerar mais de uma saida (na 9.5,
a urgencia e depois a oferta de aviso). O tenant entra porque mensagens.id e unico
entre todas as clinicas.

O conflito da chave primaria e checado entre todas as clinicas, fora do RLS. Por
isso, quando o INSERT nao grava, a linha existente precisa ser a mesma saida. Se
for de outra clinica ou for outra mensagem, a saida nao pode sumir em silencio,
como ja acontece com a entrada (ColisaoIdEntreTenants em app/jobs/queue.py).
"""
import json
import uuid

from sqlalchemy import text

from app.core.erros import ErroPermanente

TIPO_URGENCIA = "urgencia"

_NAMESPACE_SAIDA = uuid.UUID("0b7f3c52-6d1e-4c8a-9f4e-7a5d2e1c9b30")


class ColisaoIdSaida(ErroPermanente):
    """O id da saida ja esta ocupado por outra mensagem, desta ou de outra clinica.

    Permanente: o id e deterministico, entao uma nova tentativa colide de novo.
    """


def id_saida(tenant_id, mensagem_id: str, tipo: str) -> str:
    """Id da saida do tipo dado que responde a mensagem_id, no tenant.

    O nome do UUID5 e uma lista em JSON, e nao os campos colados com separador,
    para que um id de entrada com ":" nao gere o mesmo nome de outra combinacao.
    """
    nome = json.dumps([str(tenant_id), mensagem_id, tipo])
    return uuid.uuid5(_NAMESPACE_SAIDA, nome).hex


def gravar_saida(
    session, tenant_id, contato_telefone, mensagem_id, tipo: str, conteudo: str, *, depois_de=None,
) -> str:
    """Grava a mensagem como saida, sem commit. Devolve o id.

    Se a saida deste tipo para esta mensagem ja existir, nada e gravado de novo.
    Se o id estiver ocupado por outra mensagem, levanta ColisaoIdSaida.
    """
    saida_id = id_saida(tenant_id, mensagem_id, tipo)
    parametros = {
        "id": saida_id,
        "t": str(tenant_id),
        "tel": contato_telefone,
        "c": conteudo,
        "anterior": depois_de,
    }
    inserida = session.execute(
        text(
            "INSERT INTO mensagens (id, tenant_id, contato_telefone, conteudo, direcao, criada_em) "
            "VALUES (:id, :t, :tel, :c, 'saida', COALESCE("
            "(SELECT GREATEST(clock_timestamp(), criada_em + interval '1 microsecond') FROM mensagens "
            "WHERE id = :anterior AND tenant_id = :t AND contato_telefone = :tel AND direcao = 'saida'), now())) "
            "ON CONFLICT (id) DO NOTHING "
            "RETURNING id"
        ),
        parametros,
    ).first()
    if inserida is None:
        # A policy so deixa ver linhas do tenant da sessao, e o filtro de tenant e
        # a segunda barreira. Sem ele, numa conexao sem RLS, a linha de outra
        # clinica passaria por esta saida.
        mesma = session.execute(
            text(
                "SELECT 1 FROM mensagens WHERE id = :id AND tenant_id = :t "
                "AND direcao = 'saida' AND contato_telefone = :tel AND conteudo = :c"
            ),
            parametros,
        ).first()
        if mesma is None:
            # Sem ids na mensagem: o worker grava o texto em last_error
            raise ColisaoIdSaida("id da saida ja ocupado por outra mensagem")
    return saida_id
