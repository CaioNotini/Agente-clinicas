```
Papel: Define como a fila reúne mensagens de entrada da mesma conversa na tarefa 9.8.
Entrada: docs/status.md
Relaciona-se com: ../pendencias.md, ../arquitetura/fluxo-mensagem.md, ./0005-ordem-por-conversa.md, ./0008-conclusao-atomica-do-job.md
```

# 0017: Agrupamento de mensagens por conversa

## Contexto

O paciente pode dividir um pedido em várias mensagens. O [fluxo de entrada](../arquitetura/fluxo-mensagem.md) prevê tratá-las em conjunto. Hoje a [fila](../../app/jobs/queue.py) grava uma mensagem e cria um job por entrada inédita. A [P-002](../pendencias.md#p-002) define a janela para a tarefa 9.8.

## Alternativas consideradas

Enfileirar cada fragmento separadamente mantém o comportamento atual e pode gerar respostas antes que o paciente complete o pedido. Reabrir um lote após uma falha mudaria a entrada da tentativa seguinte e poderia encurtar o backoff.

## Decisão

Cada conversa admite um único lote aberto. Um índice único parcial em `jobs (tenant_id, contato_telefone)` abrange jobs `PROCESS_INBOUND_MESSAGE` com `status = 'pending'` e `attempts = 0`. A coluna de contato já existe. A primeira captura e a recaptura de um órfão incrementam `attempts` no [worker](../../app/jobs/worker.py).

1. Gravar a mensagem com a deduplicação atual. Uma reentrega duplicada termina aqui e preserva a janela. Na mesma transação, fazer o upsert do job e vincular a entrada ao ID retornado por meio de `mensagens.job_id`. O vínculo previsto para a 9.8 usa FK composta por tenant e chave única correspondente em jobs, conforme o [ADR 0007](./0007-fks-compostas-por-tenant.md). Mensagens de saída e dados anteriores podem existir sem esse vínculo.
2. Uma entrada comum abre a janela de 4 segundos. No conflito, o `DO UPDATE` de um lote comum calcula `least(jobs.criada_em + 12 s, agora + 4 s)`. Se a nova entrada for urgente pela regra, o lote recebe a marca de urgência e fica elegível imediatamente. O lote conserva a marca: uma entrada posterior pode juntar-se a ele, mas nunca adiar seu `run_at`. Um job vencido que o worker ainda não capturou continua aberto, inclusive depois do teto. Seu prazo nunca ultrapassa o teto, mesmo com o worker atrasado.
3. A captura fecha a composição. Se o upsert vencer a disputa, a captura abrange também a nova entrada. Se a captura vencer, a entrada vai para outro lote aberto ou cria um novo. Em retry o lote mantém os mesmos membros e o backoff. O índice permite que outro lote aguarde sua vez. A precedência entre jobs segue o [ADR 0005](./0005-ordem-por-conversa.md).
4. Preservar a ordem de incorporação das entradas ao lote, inclusive quando os horários coincidirem. O processamento lê os textos nessa ordem e os concatena com separação entre mensagens. Aplica a regra de urgência a cada entrada e preserva a prioridade da decisão 13 no lote inteiro, inclusive com atendimento humano ativo. Em confirmação, respostas conflitantes no lote são ambíguas e a ação pendente aguarda esclarecimento.
5. Quando couber auditoria, registrar os IDs das entradas na ordem de processamento. O texto individual fica em `mensagens`, conforme o [ADR 0013](./0013-conteudo-da-auditoria.md). Os efeitos e a conclusão do job seguem na mesma transação, conforme o [ADR 0008](./0008-conclusao-atomica-do-job.md).

## Justificativa

O índice arbitra chegadas concorrentes para o mesmo contato na mesma clínica. A transação impede que o worker capture um lote com vínculo parcialmente gravado. O relógio do job dá a todas as renovações a mesma origem para o teto.

## Consequências

Uma urgência atrás de um job em retry respeita a ordem da conversa. Com três tentativas, esse job pode acrescentar até 180 segundos de intervalos de retry (60 + 120). Processamento e espera pelo worker somam tempo a esses intervalos. A pausa por 401 ou 403 e o caminho de urgência por regra são tratados na [P-007](../pendencias.md#p-007).

Na 9.8, usar relógio injetado, sem sleep, para verificar janela inicial, renovação, teto, duplicata sem renovação, urgência seguida de entrada comum e worker atrasado com prazo vencido. Nos testes de concorrência, disputar chegada com chegada e chegada com captura, verificando composição única, ordem e isolamento do mesmo telefone em clínicas diferentes. Cobrir retry, recaptura de órfão, IDs de auditoria, confirmação conflitante e urgência em qualquer posição do lote.

## Status

Aceita
