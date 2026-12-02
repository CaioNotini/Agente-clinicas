```
Papel: Escopo do MVP e plano de construção, seções 10 e 11 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

## 10. Escopo do MVP

| Dentro do MVP                                                          | Fora do MVP                                                                                                     |
| ---------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| Atendimento via WhatsApp com agente de IA                              | Adaptadores de Google Calendar, iClinic e Feegow                                                                |
| Agendamento, remarcação e cancelamento                                 | Celery e Redis                                                                                                  |
| Lembretes T-7 e T-1 com regras de borda                                | Multi-AZ e VPC privada                                                                                          |
| Conteúdo administrativo por clínica no contexto, com filtro de categoria | Conversa transferida para o WhatsApp pessoal do responsável                                                     |
| Handoff com notificação e takeover pelo painel                         | Deploy em containers gerenciados e autoscaling                                                                  |
| **Painel de monitoramento** com agenda, conversas, handoffs e métricas | Observabilidade dedicada (Langfuse etc.)                                                                        |
| Login do painel, com acesso restrito à própria clínica                 | Fluxo self-service de conexão de WhatsApp                                                                       |
| Resumo diário pelo WhatsApp do responsável                             | Tela de consentimento, wording jurídico e atendimento automatizado de pedidos de privacidade (depois do piloto) |
| Configuração por clínica como dado                                     | Valores comerciais (definidos depois do desenvolvimento)                                                        |
| Schema de consentimento e direitos do titular, ainda vazio             | MCP como requisito (é opcional). O prompt caching é usado no bloco da clínica (ADR 0015)                        |
| Teste de isolamento entre clínicas                                     | RAG com embeddings, até o gatilho do ADR 0015                                                                   |

## 11. Plano de construção

Fonte única das etapas 0 a 21, suas entregas e dependências: [`etapas.md`](../etapas.md).
Qualquer decisão técnica (D-xx) ou questão em aberto (Q-xx) citada nas entregas continua definida aqui, na seção 3 e na seção 13.
