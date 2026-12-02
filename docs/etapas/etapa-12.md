```
Papel: Especificação da etapa 12, endurecimento de concorrência e isolamento.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 12: endurecimento de concorrência e isolamento

- **Depende de:** etapas 10 e 11.
- **Base:** D-04, D-05, D-06, D-07 e seção 9.3 da [arquitetura](../arquitetura/ambientes-e-testes.md#93-testes).
- **Objetivo:** consolidar os testes que protegem o sistema contra falhas de concorrência e de isolamento, incluindo tarefas assíncronas.
- **Tarefas:**
  - 12.1 testes de concorrência reunidos e executados no CI.
  - 12.2 isolamento verificado também para jobs e lembretes.
  - 12.3 prompt caching, somente se o ganho for medido.
- **Código:** `tests/concurrency/`, `tests/isolation/`.
- **Critério de pronto:** os testes de concorrência e isolamento passam no CI, qualquer ganho de prompt caching fica registrado com medição, e os itens de "Estudo pronto" em [estudo.md, seção 9](../estudo.md#9-critério-de-pronto-e-readme) estão atendidos.
