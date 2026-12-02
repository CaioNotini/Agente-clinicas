```
Papel: Stack, componentes, credenciais, estrutura do código e interfaces, seções 4 a 6 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

## 4. Stack

| Camada                 | MVP                                                     | Projeto de estudo                                  | Ponto de troca                              |
| ---------------------- | ------------------------------------------------------- | -------------------------------------------------- | ------------------------------------------- |
| Backend                | Python + FastAPI                                        | Python + FastAPI                                   | não se aplica                                           |
| Banco                  | PostgreSQL no Supabase, RLS ativo, pgvector sem uso     | PostgreSQL em Docker Compose, RLS ativo, pgvector sem uso | String de conexão, migrations               |
| Fila                   | Tabela `jobs` + worker com `SKIP LOCKED`                | Igual                                              | não se aplica                                           |
| IA                     | Claude Haiku via AWS Bedrock                            | Claude Haiku via API direta da Anthropic           | `BedrockClient` substitui `AnthropicClient` |
| Embeddings             | Não usa ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md))                                         | Igual                                              | não se aplica                                           |
| Canal                  | WhatsApp Cloud API                                      | CLI                                                | `WhatsAppClient` substitui `CliChannel`     |
| Painel                 | Aplicação web para a clínica (Q-17 define a tecnologia) | Painel mínimo na etapa 14, mesma tecnologia        | não se aplica                                           |
| Autenticação do painel | A definir (Q-17), com tabela `usuarios_painel`          | Igual                                              | não se aplica                                           |
| Execução               | Container Docker na Lightsail, instância única          | Docker Compose local                               | Deploy                                      |
| Segredos               | AWS Secrets Manager                                     | Arquivo `.env` fora do repositório                 | Leitura de segredos                         |
| Observabilidade        | Métricas da Lightsail + log estruturado no Postgres     | Log estruturado no Postgres                        | não se aplica                                           |
| Testes e CI            | pytest, CI, teste de isolamento entre clínicas          | pytest, CI, teste de isolamento entre clínicas     | não se aplica                                           |

## 5. Arquitetura de componentes

```
                    ┌─────────────────────────────┐
  Paciente ──────►  │ WhatsApp (Meta Cloud API)   │ ◄── Responsável (painel)
                    └──────────────┬──────────────┘
                                   │ webhook (assinatura X-Hub-Signature-256)
                                   ▼
┌──────────────────────── Lightsail (instância única, Docker) ────────────────────────┐
│                                                                                      │
│  ┌──────────────────┐   ┌──────────────────────────────────┐  ┌──────────────────┐  │
│  │ API (FastAPI)    │   │ Worker (mesmo código-base)       │  │ Painel web       │  │
│  │ - webhook        │   │ - consome jobs (SKIP LOCKED)     │  │ - agenda         │  │
│  │ - grava mensagem │   │ - trava conversa (FOR UPDATE)    │  │ - conversas      │  │
│  │ - cria job       │   │ - classifica, decide, chama tools│  │ - handoffs       │  │
│  │ - /health        │   │ - varredura de lembretes (15 min)│  │ - métricas       │  │
│  └────────┬─────────┘   │ - notifica handoff               │  └────────┬─────────┘  │
│           │             └──────┬──────────────┬────────────┘           │            │
└───────────┼────────────────────┼──────────────┼────────────────────────┼────────────┘
            │ TLS                │ TLS          │ TLS (IAM)              │ TLS
            ▼                    ▼              ▼                        ▼
┌────────────────────────┐ ┌──────────────┐ ┌──────────────────┐ ┌────────────────────┐
│ Supabase (PostgreSQL)  │ │ AWS Bedrock  │ │ AWS Secrets Mgr  │ │ Usuários da clínica│
│ - tenant_id + RLS      │ │ Haiku        │ │ tokens Meta      │ │ (login no painel)  │
│ - conteúdo da clínica  │ │              │ └──────────────────┘ └────────────────────┘
│ - jobs, conversas,     │ │ retenção zero│
│   agenda, handoffs,    │ └──────────────┘
│   log_auditoria        │
└────────────────────────┘
```

**Regras de rede.** O banco aceita conexão apenas com TLS e, quando o plano permitir, apenas do IP fixo da Lightsail. A aplicação não expõe o banco. O webhook da Meta é o único endpoint público de integração, validado pela assinatura. O painel é o único acesso humano, protegido por login.

**Quem usa qual credencial.**

| Processo                        | Credencial de banco                  | Acesso à AWS                                         |
| ------------------------------- | ------------------------------------ | ---------------------------------------------------- |
| API e painel (requisições)      | Role da aplicação, sujeita a RLS     | Bedrock e Secrets Manager, via credencial IAM mínima |
| Worker e varredura de lembretes | Role `worker_jobs` com BYPASSRLS     | Igual                                                |
| Migrations                      | Role de migração, usada só no deploy | Não usa                                              |

O worker usa `worker_jobs` só para a fila de jobs. Escritas específicas de clínica feitas pelo worker passam por sessão da role da aplicação, sujeita a RLS. Ver [ADR 0002](../decisions/0002-contas-de-banco.md).

## 6. Estrutura do código

A estrutura é a mesma do plano de estudo. Os módulos de núcleo (`core`, `classification`, `jobs`, `tools`, `conhecimento`, `reminders`, `auditoria`) não importam implementação concreta de canal, LLM ou agenda. Dependem só das interfaces.

```
agente-clinica/
├── app/
│   ├── core/            # estados, transições, orquestração da mensagem
│   ├── channels/        # base.py (Channel), cli.py (estudo), whatsapp.py (MVP)
│   ├── llm/             # base.py (LLMClient), anthropic_client.py (estudo), bedrock_client.py (MVP)
│   ├── agenda/          # base.py (AgendaProvider), agenda_propria.py
│   ├── jobs/            # fila, worker, retries, status
│   ├── classification/  # baseline por regra + classificador com LLM
│   ├── conhecimento/    # ficha.py e bloco.py (bloco da clínica para o contexto) e resposta.py (resposta administrativa) (ADR 0015)
│   ├── tools/           # as 3 ferramentas expostas ao modelo
│   ├── reminders/       # ReminderService e varredura
│   ├── handoff/         # abertura de handoff, notificação, takeover (human_mode)
│   ├── auditoria/       # escrita em log_auditoria, handoffs e consents
│   ├── painel/          # rotas e telas do painel da clínica
│   ├── auth/            # login, usuários do painel, permissões por clínica
│   └── db/              # modelos (migrations do Alembic ficam na raiz do repo, ver ADR 0001)
├── tests/
│   ├── unit/            # regras de negócio sem I/O
│   ├── integration/     # banco real, fila, lock
│   ├── concurrency/     # dois workers, mensagens seguidas
│   └── isolation/       # vazamento entre clínicas (obrigatório)
├── eval/                # conversas simuladas, tentativas de desvio, run_eval.py
├── docker-compose.yml
└── README.md
```

### Interfaces

| Interface         | Responsabilidade                                                           | Estudo                   | MVP                      | Etapa  |
| ----------------- | -------------------------------------------------------------------------- | ------------------------ | ------------------------ | ------ |
| `Channel`         | Receber e enviar mensagem. Enviar template fora da janela de 24h           | `CliChannel`             | `WhatsAppClient`         | 3 e 17 |
| `LLMClient`       | Completar com ferramentas, saída estruturada e contexto em cache. Registrar tokens, inclusive os de cache, e latência | `AnthropicClient`        | `BedrockClient`          | 6 e 16 |
| `AgendaProvider`  | Disponibilidade por expediente e ocupação, criar, cancelar, ler e listar   | `AgendaPropria`          | `AgendaPropria`          | 5      |
| `ReminderService` | Enviar lembrete e registrar resposta                                       | Igual                    | Igual                    | 11     |

O `LLMClient` normaliza o formato de resposta e de chamada de ferramenta. O restante do código não sabe qual provedor está por trás. Contrato, erros e configuração no [ADR 0010](../decisions/0010-llmclient.md). Desde a etapa 8, o parâmetro `contexto_cacheado` põe o bloco da clínica numa primeira mensagem `user` com o marcador de cache, e a resposta traz os tokens gravados e lidos do cache.

O bloco da clínica é montado em [`app/conhecimento/`](../../app/conhecimento/): a ficha, gerada pelo código a partir das tabelas, sem os itens sem dado, e o texto permitido e ativo de `conhecimento_clinica`, com filtro de tenant e de categoria na consulta. O tamanho é estimado em 2 caracteres por token, medido no teste real da 8.8, com os logs `bloco_clinica` e `bloco_clinica_acima_do_limite`, só com números ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)).

O `AgendaProvider` é a porta de persistência da agenda e não aplica regras de negócio. A disponibilidade dele responde só o que uma agenda externa também saberia: os inícios livres segundo o expediente e a ocupação do profissional. As regras da clínica, como antecedência mínima e máxima, são aplicadas por cima pelo serviço de agendamento ([`app/agenda/servico.py`](../../app/agenda/servico.py), tarefa 5.3).
