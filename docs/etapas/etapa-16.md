```
Papel: Especificação da etapa 16, migração para Bedrock.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 16: migração para Bedrock

- **Depende de:** etapas 10 e 15.
- **Base:** D-13.
- **Objetivo:** trocar o provedor do modelo para o Bedrock, mantendo a mesma suíte de avaliação.
- **Tarefas:**
  - 16.1 `BedrockClient` com o identificador exato do modelo.
  - 16.2 removida: a validação de retenção zero para embeddings saiu com o [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md).
  - 16.3 reexecução da suíte de avaliação.
  - 16.4 comparação com o resultado do estudo.
- **Código:** `app/llm/bedrock_client.py`.
- **Critério de pronto:** a suíte roda no Bedrock, e o recall de `clinico_bloqueado` e `urgencia` não cai em relação ao estudo.
