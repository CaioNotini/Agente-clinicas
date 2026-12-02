```
Papel: Especificação da etapa 11, lembretes T-7 e T-1.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 11: lembretes T-7 e T-1

- **Depende de:** etapa 5.
- **Base:** D-18, seção 8.2 da [arquitetura](../arquitetura/lembretes.md#82-lembretes), Q-13 e a decisão 18 do [guia de respostas](../guias_respostas/guia_respostas.md).
- **Objetivo:** enviar lembretes com a regra de antecedência, tratar remarcação e cancelamento, e fazer um segundo envio do T-1 quando não houver resposta.
- **Tarefas:**
  - 11.1 regra de antecedência para consultas com 7 dias ou mais, entre 1 e 7 dias e com menos de 1 dia.
  - 11.2 tabela `lembretes` com índice de pendentes.
  - 11.3 varredura a cada 15 minutos, criando jobs `SEND_REMINDER`.
  - 11.4 remarcação recalcula os lembretes, e cancelamento os remove.
  - 11.5 segundo envio do T-1 quando não há resposta até o fim do tempo de espera, e nenhum lembrete depois dele. Não abre handoff.
- **Código:** `app/reminders/`, `tests/unit/`, `tests/concurrency/`.
- **Critério de pronto:** testes dos casos de borda (7 dias exatos, 1 dia exato e menos de 1 dia), de remarcação e do segundo envio do T-1 passam. O teste do segundo envio confere que não há terceiro envio nem handoff.
- **Atenção:** o valor da janela de cancelamento precisa ser maior que 1 dia para o T-1 ter utilidade (Q-13).
