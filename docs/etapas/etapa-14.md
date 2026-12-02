```
Papel: Especificação da etapa 14, painel de monitoramento.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 14: painel de monitoramento

- **Depende de:** etapa 13 e a decisão de Q-17.
- **Base:** D-22, seções [5](../arquitetura/componentes.md#5-arquitetura-de-componentes) e [12](../arquitetura/operacao-seguranca.md#12-operação-segurança-e-lgpd) da arquitetura.
- **Objetivo:** permitir que a clínica veja agenda, conversas, handoffs e métricas, e assuma conversas.
- **Tarefas:**
  - 14.1 registro da tecnologia do painel em ADR.
  - 14.2 login e tabela `usuarios_painel`.
  - 14.3 telas de agenda, conversas, handoffs e métricas.
  - 14.4 teste de isolamento para o painel.
- **Código:** `app/painel/`, `app/auth/`, `tests/isolation/`.
- **Critério de pronto:** um usuário de uma clínica não vê dados de outra pela interface, verificado por teste, e um handoff pode ser assumido pelo painel.
