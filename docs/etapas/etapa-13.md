```
Papel: Especificação da etapa 13, handoff completo e notificação.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

---

## Marco C: handoff e painel

### Etapa 13: handoff completo e notificação

- **Depende de:** etapas 7 e 12.
- **Base:** D-29, seção 8.4 da [arquitetura](../arquitetura/handoff.md#84-handoff-e-painel) e Q-18.
- **Objetivo:** abrir handoffs com motivo, notificar o responsável configurado pela clínica, pausar o bot na conversa e devolvê-la ao bot quando o responsável terminar.
- **Tarefas:**
  - 13.1 abertura de handoff com motivo. Inclui a transição da conversa para `escalada`, validada pelo grafo de [`decisions/0003-grafo-de-transicoes.md`](../decisions/0003-grafo-de-transicoes.md). A etapa 5 só grava o handoff, sem mudar o estado.
  - 13.2 job `NOTIFY_HANDOFF`, com canal simulado no estudo.
  - 13.3 `human_mode` e devolução ao bot.
- **Código:** `app/handoff/`, `tests/unit/`.
- **Critério de pronto:**
  - um handoff aberto cria o job de notificação.
  - uma conversa com `human_mode` ativo não recebe resposta do bot, exceto a mensagem de urgência (seção 8.1 da [arquitetura](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida)), verificado por teste.
  - a devolução ao bot registra o fim do handoff.
