```
Papel: Fluxo da mensagem recebida, seção 8.1 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

### 8.1 Mensagem recebida

```
Mensagem (WhatsApp ou CLI)
 ↓
Channel.receive → grava em mensagens (mensagens.id é a chave primária, com o identificador da mensagem na Meta. Duplicada é ignorada)
 ↓
Cria job PROCESS_INBOUND_MESSAGE (pending) e confirma recebimento

[worker]
 ↓
SELECT ... FROM jobs ... FOR UPDATE SKIP LOCKED                  trava do job, sem job anterior pendente da conversa (ADR 0005)
 ↓
SELECT estado_conversa FROM conversas WHERE id = ... FOR UPDATE  trava da conversa
 ↓
Classificação: lista de intenções, cada uma com categoria + confiança (decisão 23, ADR 0012)
 ↓
Há urgencia na lista? → mensagem de segurança fixa (192 ou pronto-socorro, incondicional, e CVV 188) + log_auditoria,
 │                      sempre e na hora, mesmo com human_mode = true (decisão 13). Nenhuma outra intenção é
 │                      respondida e a ação pendente anterior é descartada. Depois, em mensagem separada, a oferta
 │                      de avisar o profissional, exceto com human_mode ativo ou conversa em escalada (decisão 27).
 │                      A conversa vai para aguardando_confirmacao. Aceite → escalada. Recusa ou expiração → idle.
 │                      O handoff é secundário e não é a via de resposta prometida ao paciente
 ↓
Se human_mode = true → não responde. A mensagem aparece no painel
 ↓
Há clinico_bloqueado na lista? → tratado primeiro, com uma das duas respostas da seção 8.3. As demais intenções vêm depois
 ↓
Demais intenções
 ├─ administrativo / agendamento  → resposta com o conteúdo da clínica no contexto e function calling. Sem a informação → oferece handoff ou seguir no automático (decisão 2)
 └─ ambiguo (nenhuma intenção acima do limite) → 1 esclarecimento → oferta de handoff se persistir
 ↓
Channel.send_text(...)
 ↓
UPDATE estado_conversa; COMMIT; job = done
```

As duas travas resolvem problemas diferentes. `SKIP LOCKED` impede que dois workers peguem o mesmo job. `FOR UPDATE` na conversa impede que duas mensagens da mesma conversa sejam processadas ao mesmo tempo.

**Prioridade entre intenções (decisão 23, refinada em 2026-11-26).** A classificação devolve uma lista de intenções, e o agente responde a todas, com duas exceções. Com `urgencia` na lista, só a mensagem de urgência sai. Com `clinico_bloqueado`, ele é tratado primeiro e as demais intenções são respondidas depois. Com as duas na lista, vale a urgência. O formato da saída, os limites e a regra de prioridade estão no [ADR 0012](../decisions/0012-saida-da-classificacao.md).

**Urgência antes do `human_mode` (decisão 13).** A urgência é verificada antes do `human_mode`, então a mensagem fixa sai mesmo numa conversa assumida por um humano. Depois dela, a ação pendente anterior é descartada e, em mensagem separada, o agente oferece avisar o profissional, sem oferecer agendamento (decisão 27). A oferta nunca condiciona a orientação de emergência, que já saiu. A conversa vai para `aguardando_confirmacao`. Se o paciente aceitar, o handoff abre e a conversa vai para `escalada`. Se recusar ou a oferta expirar, volta para `idle`. Com `human_mode` ativo, e numa conversa que já está em `escalada`, só a mensagem fixa sai, sem oferta, e o estado continua como está. Numa conversa `encerrada`, ela passa por `idle` antes. A aresta `idle -> aguardando_confirmacao` entra pela revisão de 2026-11-26 do [ADR 0003](../decisions/0003-grafo-de-transicoes.md) ([P-015](../pendencias.md#p-015)). A oferta e as transições entram na tarefa 9.5, porque dependem da ação pendente ([P-017](../pendencias.md#p-017)). Até lá, só a mensagem fixa sai. A consequência é o custo: verificar a urgência antes do `human_mode` faz toda mensagem de conversa assumida passar pela classificação. Em conversa com `human_mode` ativo, a verificação de urgência usa só a regra da tarefa 7.1, sem chamada ao LLM ([ADR 0012](../decisions/0012-saida-da-classificacao.md)).

**Mensagem que sai antes da etapa 17.** Até a etapa 17, a mensagem de urgência "sai" quando é gravada em `mensagens` com `direcao = 'saida'`, na mesma transação da conclusão do job, com id determinístico por mensagem de entrada e tipo de saída, que impede uma segunda saída do mesmo tipo para a mesma mensagem. Se o id já estiver ocupado por outra mensagem, o job vai para `dead` com erro permanente, em vez de perder a saída em silêncio. A entrega pelo canal entra na etapa 17, como job de envio gravado na mesma transação (revisão de 2026-12-01 do [ADR 0008](../decisions/0008-conclusao-atomica-do-job.md)).

**Agrupamento de mensagens (planejado, decisões 10 e 14).** Mensagens seguidas do mesmo contato serão agrupadas e tratadas como uma só. A espera é de 4 segundos, renovada a cada mensagem nova, com teto de 12 segundos. Mensagem com palavra de urgência não espera. A espera usa o `run_at` do job e mantém a ordem do [ADR 0005](../decisions/0005-ordem-por-conversa.md). Os valores são iniciais e serão ajustados com dados da etapa 10 e do piloto. O mecanismo ainda não existe. O ADR do agrupamento é a [P-002](../pendencias.md#p-002). A palavra de urgência que dispensa a espera depende da regra da tarefa 7.1, e num áudio ela só aparece depois da transcrição.

Um job que falha volta para `pending` até `max_attempts`. A exceção é o erro permanente (`ErroPermanente`, em [`app/core/erros.py`](../../app/core/erros.py)), como `ConfiguracaoInvalida` e `MisturaDeTenants`. Uma nova tentativa falharia igual e só atrasaria as mensagens seguintes da conversa. O job vai para `dead` na primeira falha, e o worker registra um log estruturado de erro com `tenant_id`, o id do job e o tipo do erro (tarefa 5.4).

O retry que volta para `pending` tem backoff (tarefa 6.4): o `run_at` do job é adiado por um atraso exponencial com teto, com a fórmula e os valores no [ADR 0010](../decisions/0010-llmclient.md). Sem isso, o retry seria imediato e, com a chamada de IA no processamento, geraria rajada de custo. O backoff atua só no retry. O caminho de `dead` e o de `done` não mexem no `run_at`. Pela ordem por conversa do [ADR 0005](../decisions/0005-ordem-por-conversa.md), um `run_at` futuro do job anterior continua bloqueando as mensagens seguintes da conversa, porque a regra de ordem olha o status e não o `run_at`. O efeito prático também está no ADR 0010.

Nas etapas 3 a 5 não há classificação de intenção. A IA entra a partir da etapa 6, por cima do motor de estados que já funciona. A classificação entra na etapa 7, primeiro por regra, como baseline, e depois com LLM. A sequência está em [`etapas.md`](../etapas.md).
