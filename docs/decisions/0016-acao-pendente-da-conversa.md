```
Papel: Define a ação pendente da conversa e o contrato das ferramentas da etapa 9.
Entrada: docs/status.md
Relaciona-se com: ../pendencias.md, ../etapas/etapa-09.md, ./0007-fks-compostas-por-tenant.md, ./0008-conclusao-atomica-do-job.md, ./0011-lock-de-agenda-por-profissional.md
```

# 0016: Ação pendente da conversa e ferramentas por estado

## Contexto

A tarefa 9.1 da [etapa 9](../etapas/etapa-09.md) enumera três ferramentas e o objetivo conta quatro. O contrato aprovado segue a [P-001](../pendencias.md#p-001), a [P-071](../pendencias.md#p-071) e a [P-072](../pendencias.md#p-072). Ele distingue a proposta feita durante a conversa da autorização do paciente para alterar a agenda.

## Alternativas consideradas

A execução direta pelo modelo, sugerida pelos nomes antigos da tarefa 9.1, permitiria alterar a agenda antes da confirmação do paciente. Uma lista única para todos os estados também permitiria solicitar ações incompatíveis com a fase da conversa.

## Decisão

O modelo dispõe de cinco ferramentas. O código valida cada chamada pelo estado da conversa e executa a mudança de agenda somente no turno de confirmação do paciente.

### Contrato das ferramentas

- `verificar_disponibilidade` consulta a agenda e filtra os horários em que o próprio contato já tem consulta, conforme a [P-012](../pendencias.md#p-012).
- `propor_agendamento`, `propor_cancelamento` e `propor_remarcacao` pedem ao código que valide e grave uma ação pendente. A agenda permanece intacta nesse turno. A remarcação preserva profissional e serviço, conforme a [P-071](../pendencias.md#p-071).
- `registrar_dados_paciente` aceita somente `nome`, `data_nascimento` e `convenio` durante a coleta. O código valida os valores e aplica o ciclo de armazenamento e limpeza da [P-072](../pendencias.md#p-072).

O código obtém `tenant_id`, `contato_telefone` e `mensagem_id` do contexto autorizado e rejeita qualquer chamada que forneça um desses argumentos. A consulta de convênio e as ofertas de handoff e de aviso de urgência pertencem ao código, conforme a [P-067](../pendencias.md#p-067), a [P-014](../pendencias.md#p-014) e a [P-017](../pendencias.md#p-017).

### Ação pendente e confirmação

A conversa guarda uma ação pendente de agendar, cancelar, remarcar ou abrir handoff. As colunas tipadas de `conversas` registram tipo, profissional, serviço, início, agendamento e expiração. Um `CHECK` garante a coerência dos campos com o tipo e as referências usam [FKs compostas por tenant](./0007-fks-compostas-por-tenant.md). O código monta o resumo apresentado ao paciente.

Em `aguardando_confirmacao`, uma nova proposta aceita substitui a ação pendente. A confirmação passa a valer para a nova proposta. A ação expira em 15 minutos. Depois da expiração, o código pede nova confirmação. Respeitada a prioridade da urgência, o parser reconhece a confirmação antes do LLM, conforme a [P-006](../pendencias.md#p-006). Nesse turno, o código executa a ação confirmada sem chamar o modelo. Para criar ou remarcar, reconfere a disponibilidade e oferece os próximos horários se a vaga tiver sido ocupada.

### Critérios de teste do registry

Para cada estado, conferir a lista exposta ao modelo e a rejeição pelo código de toda chamada fora da linha correspondente.

| Estado | Ferramentas permitidas |
| --- | --- |
| `idle` | `verificar_disponibilidade`, `propor_cancelamento`, `propor_remarcacao` |
| `coletando_info` | `verificar_disponibilidade`, `registrar_dados_paciente`, `propor_agendamento` |
| `aguardando_confirmacao` | `verificar_disponibilidade`, `propor_agendamento`, `propor_cancelamento`, `propor_remarcacao` |
| `escalada` | Nenhuma |
| `encerrada` | Nenhuma |

Cobrir também a rejeição dos três argumentos de contexto em cada ferramenta. Em `coletando_info`, testar a rejeição de `propor_agendamento` quando faltar campo obrigatório. No fluxo de confirmação, verificar que uma proposta aceita substitui a anterior, que propor preserva a agenda e que só a ação vigente é executada após confirmação, sem chamada ao LLM.

## Justificativa

O paciente confirma um resumo produzido pelo código. Separar proposta e execução permite revalidar o horário e concluir o job com seus efeitos na mesma transação, sem manter o lock da agenda à espera da rede. Ver [ADR 0008](./0008-conclusao-atomica-do-job.md) e [ADR 0011](./0011-lock-de-agenda-por-profissional.md).

## Consequências

A implementação da etapa 9 precisa persistir a ação por conversa e aplicar a matriz tanto na exposição quanto na execução das ferramentas. O objetivo, a tarefa 9.1 e os critérios de teste da etapa serão alinhados a este contrato no fechamento.

## Status

Aceita
