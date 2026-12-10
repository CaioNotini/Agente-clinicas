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

Há quatro tipos lógicos de ação pendente: agendar, cancelar, remarcar e abrir handoff. Os três tipos de agenda usam as colunas `acao_*` da conversa. O handoff usa `oferta_handoff_motivo` e `oferta_handoff_em` na mesma linha. Somente a oferta por cancelamento fora da janela tem `oferta_handoff_agendamento_id`. Seu aceite abre o handoff e a recusa encerra a oferta. Em ambos os casos, o agendamento continua ativo. O motivo `configuracao_invalida` é um alerta operacional exclusivo de `handoffs.motivo`.

Ação e oferta exigem `aguardando_confirmacao`. Dados de coleta exigem `coletando_info` ou `aguardando_confirmacao`. O código valida a transição e grava estado e campos em um único `UPDATE`. As referências usam [FKs compostas por tenant](./0007-fks-compostas-por-tenant.md). O código valida o vínculo do agendamento com o contato autorizado antes de gravar a referência e antes do efeito. Efeito, consumo da pendência, saída e conclusão do job ficam na mesma transação, sob o lock da conversa.

O parser usa o tipo da pendência e roda após a regra de urgência, conforme a [P-006](../pendencias.md#p-006). Sem pendência, `sim` segue como mensagem comum. Uma proposta válida substitui a anterior. Quando a ação de agenda expira em 15 minutos, exige nova confirmação. Na confirmação, o código monta a resposta sem chamar o LLM. Para criar ou remarcar, reconfere a vaga e oferece os próximos horários se ela tiver sido ocupada. Agendamento e handoff são executados na 9.5. Cancelamento e remarcação são executados na 9.6.

A oferta de handoff vale por uma hora desde `oferta_handoff_em`. Em uma oferta simples vigente, `sim` aceita, `não` ou `2` recusa, e outra mensagem descarta a oferta e segue o fluxo normal. Depois de uma hora, a próxima mensagem limpa a pendência, volta a `idle` e segue como mensagem comum.

Na urgência, o código grava a orientação e depois a oferta, em ordem na mesma transação. Reprocessar o job não duplica a orientação. Com `human_mode` ativo ou em `escalada`, sai somente a orientação. Só a oferta de urgência pode coexistir com uma ação de agenda, que fica suspensa e conserva o vencimento. Com duas opções, `1` aceita o aviso e `2` restaura a ação vigente e repete a confirmação padrão sem executar a agenda. `Sim` sozinho repete as opções como ambiguidade para a contagem da 9.7. Outra resposta descarta a suspensão. Se a ação estiver vencida ao escolher `2`, é descartada e aplica-se a decisão 11, que exige nova confirmação.

Os dados do paciente pertencem à coleta, são mantidos na substituição de propostas de agendamento e durante a suspensão. Descartar a suspensão, abrir handoff ou expirar definitivamente limpa ação, oferta e coleta junto à escrita de estado. Voltar a `idle` ou propor cancelamento ou remarcação também limpa a coleta. Se uma urgência interromper a coleta sem ação de agenda, recusar o aviso volta a `idle` e apaga a coleta.

Cadastro sem configuração bloqueia a proposta de agendamento, mas permite oferta confirmável de handoff. O teto de rodadas também gera oferta confirmável. Com agenda pendente, a falta de informação administrativa e o bloqueio clínico geram a respectiva mensagem fixa e reapresentam a confirmação sem oferecer handoff ou renovar o vencimento. A revisão da decisão 27 e da P-013 está em Pendências de documentação. O gatilho de ambiguidade persistente entra na 9.7.

O downgrade do schema retorna a `idle` as conversas com ação ou oferta e remove os dados de coleta e pendências. O motivo `cancelamento_fora_janela` já normalizado não volta à grafia legada.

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
