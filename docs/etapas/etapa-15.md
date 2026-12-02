```
Papel: Especificação da etapa 15, migração para Supabase.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

---

## Marco D: migração e entrega

### Etapa 15: migração para Supabase

- **Depende de:** etapa 12.
- **Base:** D-02, D-21, D-23, D-24 e seção 8 da [arquitetura](../arquitetura.md#8-fluxos-principais).
- **Objetivo:** mover o banco para o Supabase sem alterar o schema nem as regras de isolamento.
- **Tarefas:**
  - 15.1 projeto Supabase no plano Free para testes.
  - 15.2 aplicação das migrations.
  - 15.3 validação de BYPASSRLS para `worker_jobs` (Q-02).
  - 15.4 validação do pooler em modo transação com os locks (Q-03).
  - 15.5 teste de restauração de backup.
- **Critério de pronto:** as migrations sobem no Supabase, a suíte de isolamento passa contra ele, os testes de lock passam e a restauração é registrada.
- **Atenção:** o plano Pro só é contratado no piloto (D-21).
