---
paths:
  - "app/db/**"
  - "migrations/**"
  - "tests/isolation/**"
  - "tests/concurrency/**"
  - "**/*.sql"
  - "scripts/definir_senhas.py"
---

# Banco, RLS e isolamento entre clínicas (regras 18 a 21 do CLAUDE.md)

A numeração é a mesma do CLAUDE.md porque código e testes citam essas regras pelo número.

18. Banco: a aplicação usa somente `app_clinicas`. Nunca usar `cnotini` (superusuário) nem `worker_jobs` (BYPASSRLS) em código de aplicação. Única exceção: o worker de jobs usa `worker_jobs` só para a tabela `jobs`, e qualquer escrita de clínica dele passa por `app_clinicas`. Ver [ADR 0002](../../docs/decisions/0002-contas-de-banco.md).
19. Testes de isolamento usam somente `app_clinicas` para verificar o RLS. Dados de teste podem ser criados com `cnotini`, mas a verificação não.
20. Toda tabela nova com `tenant_id` recebe a policy `isolamento_tenant`, entra em `TABELAS_TENANT` e é coberta pelos testes de isolamento antes de ser considerada concluída.
21. Não criar, alterar ou remover roles, policies, grants nem o RLS sem pedido explícito. Essas mudanças exigem ADR. Exceção: a policy `isolamento_tenant` em tabela nova, prevista na regra 20, já está autorizada e não exige ADR novo.

Toda mudança coberta por estas regras é tarefa crítica: especificação e plano aprovados separadamente. A regra 6 do CLAUDE.md (testar isolamento em leituras, criações, atualizações, exclusões, relacionamentos e tarefas assíncronas) continua valendo aqui.
