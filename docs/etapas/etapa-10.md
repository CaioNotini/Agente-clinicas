```
Papel: Especificação da etapa 10, suíte de avaliação.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 10: suíte de avaliação

- **Depende de:** etapas 7, 8 e 9.
- **Base:** seção 9.3 da [arquitetura](../arquitetura/ambientes-e-testes.md#93-testes), Q-05, Q-06, Q-07 e Q-08.
- **Objetivo:** medir a qualidade do agente com um conjunto fixo de conversas, para tomar decisões com dado.
- **Tarefas:**
  - 10.1 conversas simuladas em `eval/`.
  - 10.2 conjunto de tentativas de desvio.
  - 10.3 script `run_eval.py` com as métricas.
  - 10.4 comparação pontual com Sonnet.
- **Código:** `eval/`.
- **Critério de pronto:**
  - o script roda com um comando e registra os resultados com data.
  - o recall de `clinico_bloqueado` e `urgencia` é registrado.
  - Q-05, Q-06 e Q-07 são decididas com base nos resultados.
