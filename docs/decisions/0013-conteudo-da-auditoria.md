```
Papel: define o que a linha de log_auditoria guarda para as mensagens de urgencia e clinico_bloqueado, quando ela é gravada e por qual conta.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura/modelo-de-dados.md, ../arquitetura/fluxo-mensagem.md, ../arquitetura/escopo-clinico.md, ../arquitetura/operacao-seguranca.md, 0002-contas-de-banco.md, 0007-fks-compostas-por-tenant.md, 0008-conclusao-atomica-do-job.md, 0012-saida-da-classificacao.md, ../../app/auditoria/registro.py, ../../app/core/processamento.py, ../../tests/unit/test_auditoria.py, ../../tests/concurrency/test_processamento_classificacao.py
```

# 0013: Conteúdo da auditoria

## Contexto

A seção 7 da [arquitetura](../arquitetura/modelo-de-dados.md#7-modelo-de-dados) dizia que `log_auditoria` guarda "categoria e texto original". A tabela, criada na etapa 2, tem as colunas `acao`, `descricao` e `dados` (JSON). O [ADR 0012](./0012-saida-da-classificacao.md) acrescentou que a linha guarda a lista completa de intenções, a origem e a decisão, e deixou a divergência para a tarefa 7.4.

O texto da mensagem de uma urgência ou de um `clinico_bloqueado` é dado de saúde. Ele já está em `mensagens`.

## Alternativas consideradas

- **Guardar o texto original na linha de auditoria.** Descartada. Duplicaria um dado de saúde em mais uma tabela, que também teria de ser apagada na exclusão do titular (seção 12 da [arquitetura](../arquitetura/operacao-seguranca.md#12-operação-segurança-e-lgpd)). Pelo `mensagem_id`, quem tem acesso à clínica chega ao texto em `mensagens`.
- **Coluna `mensagem_id` com FK composta `(tenant_id, mensagem_id)`, como pede o [ADR 0007](./0007-fks-compostas-por-tenant.md).** Descartada. A FK exige migration e decide o que acontece com a auditoria quando a mensagem é apagada. Com `NO ACTION`, a auditoria bloquearia a exclusão do titular. Com `ON DELETE SET NULL (mensagem_id)`, o caminho seria o mesmo pendente de Postgres 15 no Supabase (C11). A linha de auditoria precisa sobreviver à exclusão da mensagem, e ela não carrega conteúdo. Por isso o `mensagem_id` fica em `dados`, como referência sem FK.
- **Gravar também as intenções abaixo do limite.** Descartada. O escopo da seção 7 são as mensagens tratadas como `urgencia` ou `clinico_bloqueado`. As intenções abaixo do limite já aparecem no log estruturado, que serve à calibração da etapa 10.
- **Número de versão mantido à mão para a regra e o prompt.** Descartada. Um número esquecido sem atualização faria a auditoria apontar para a versão errada.

## Decisão

Uma linha por mensagem cuja decisão de `decidir()` começa por `urgencia` ou `clinico_bloqueado`, sem o texto da mensagem nem o telefone:

- `acao`: a categoria tratada primeiro, `urgencia` ou `clinico_bloqueado`.
- `descricao`: frase feita só de códigos, com a categoria, a origem e o caminho.
- `dados`:
  - `mensagem_id` e `job_id`.
  - `origem`, `regra` ou `llm`. O resultado nunca mistura as origens ([ADR 0012](./0012-saida-da-classificacao.md)).
  - `caminho`, que explica a origem: `regra_urgencia` (curto-circuito da regra), `llm`, `regra_erro_llm` (erro permanente do LLM) ou `regra_saida_invalida`.
  - `intencoes`, a lista completa da classificação, com categoria, subtipo e confiança.
  - `decisao`, as intenções aceitas, na ordem de tratamento.
  - `versao`, com `regra` e `prompt` como impressões digitais (12 caracteres do SHA-256 do código da regra e do prompt com o esquema) e `modelo`, o modelo que respondeu, ou nulo quando o LLM não respondeu.
- `criada_em`: gravado em UTC pelo próprio INSERT (`now() AT TIME ZONE 'UTC'`), sem depender do fuso da sessão.
- Conta: `app_clinicas`, na sessão da conversa travada, com RLS e o `tenant_id` do job, na mesma transação da conclusão do job ([ADR 0008](./0008-conclusao-atomica-do-job.md)). A conta `worker_jobs` não grava a auditoria ([ADR 0002](./0002-contas-de-banco.md)), mesmo tendo o grant.

## Justificativa

A linha explica sozinha por que a mensagem foi tratada como urgência ou clínica: quem classificou, por qual caminho, com que confiança e com qual versão do código e do prompt. O texto fica num lugar só. A transação única garante que a linha existe se e só se o job concluiu, e o retry não a duplica.

## Consequências

- A ambiguidade da seção 7 da [arquitetura](../arquitetura/modelo-de-dados.md#7-modelo-de-dados) está resolvida. A seção passa a descrever estas colunas.
- `mensagem_id` em `dados` não tem FK. Uma mensagem apagada deixa a auditoria apontando para um id que não existe mais, sem conteúdo.
- `criada_em` continua uma coluna sem fuso, como as de `handoffs` (C10). O código novo grava UTC. A troca para `timestamptz` fica junto com o C10. (P-037)
- A impressão digital da regra muda com qualquer mudança no arquivo, inclusive em comentários. Duas versões diferentes podem ter o mesmo comportamento, mas uma versão igual garante o mesmo código.
- A exclusão do titular não precisa apagar a auditoria, porque ela não tem conteúdo nem telefone. Se a política de LGPD exigir apagar também a referência, `dados->>'mensagem_id'` localiza as linhas. (P-056)

## Revisão de 2026-12-01 (tarefa 7.5, human_mode e mensagem de saída)

### Contexto

Na tarefa 7.5, uma conversa com `human_mode` ativo passa a ser classificada só pela regra, e a mensagem de urgência passa a ser gravada como saída ([ADR 0008](./0008-conclusao-atomica-do-job.md), revisão de 2026-12-01).

### Decisão

- `caminho` ganha o valor `regra_human_mode`: conversa com `human_mode` ativo, classificada só pela regra, sem LLM ([ADR 0012](./0012-saida-da-classificacao.md)).
- `dados` ganha `mensagem_saida_id`, o id da mensagem de urgência gravada como saída, ou nulo quando nenhuma mensagem saiu. É uma referência sem FK, como o `mensagem_id`, e a exceção está na revisão de 2026-12-01 (tarefa 7.5) do [ADR 0007](./0007-fks-compostas-por-tenant.md).
- Com `human_mode` ativo, um `clinico_bloqueado` que a regra detecta também é auditado, sem mensagem de saída. O critério continua sendo a decisão, e não o envio.

### Alternativas consideradas

- Auditar só a urgência com `human_mode` ativo. Descartada: o critério da etapa 7 é que toda mensagem `clinico_bloqueado` ou `urgencia` gera auditoria.

### Justificativa

A linha continua explicando sozinha por que a mensagem foi tratada assim, e agora também aponta para o que saiu para o paciente.

### Consequências

- Uma mensagem processada duas vezes gera duas linhas de auditoria com o mesmo `mensagem_saida_id`, e uma só saída.

## Status

Aceita. Revista em 2026-12-01 (tarefa 7.5).
