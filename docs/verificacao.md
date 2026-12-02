```
Papel: O que está verificado no estado atual e o que o código garante hoje.
Entrada: docs/status.md
Relaciona-se com: status.md, decisions/README.md, arquitetura.md, ../README.md
```

# Verificação

## O que está verificado

Última verificação em 2026-12-01, no banco do Docker local. As verificações anteriores, com as contagens e as provas por mutação de cada tarefa, ficam no histórico do git de docs/status.md até o commit `6c87317`.

- API real, rodada pelo desenvolvedor em 2026-12-01: `pytest -m llm_real tests/llm_real/test_etapa7_smoke.py tests/llm_real/test_classificacao_real.py -v` = 11 testes `PASSED`, pela saída colada por ele. Execução paga, aprovada na implementação e no teste (regra 22). O smoke prova o caminho completo da etapa 7 com o modelo real: o caminho, a decisão, o subtipo do clínico, o `end_turn`, o modelo na montagem da auditoria e nenhum texto do paciente no log. A urgência com sinais de AVC, que a regra não pega, veio do LLM. Os 6 testes da 7.2 voltaram a passar depois da divisão do `llm.py` na 7.4. Os tokens não foram registrados, e 11 mensagens não medem precisão nem recall.
- Avaliação da classificação com a API real, rodada 1, pelo desenvolvedor em 2026-12-01: 183 casos escritos pelo Claude ([relatório](../eval/resultados/2026-12-01_1526.md), [casos](../eval/casos_classificacao.csv)). Prompt `1e636b81f7ca`, regra `01b25de6e06c` e limites sem mudança. Urgência com recall de 100% (45 de 45), 26 pela regra e 19 só pelo LLM, todas com confiança de 0,85 ou mais, e nenhum falso positivo. 176 casos com as categorias exatas e 172 também com o subtipo certo. 157 chamadas, US$ 0,0261, com média de 1.139 tokens de entrada e 104 de saída por chamada, cerca de 2,4 vezes abaixo da estimativa típica. O máximo de saída por chamada não foi medido.
- Avaliação da classificação, rodada 2, pelo desenvolvedor em 2026-12-01: 100 casos escritos por ele, sem nenhuma urgência ([relatório](../eval/resultados/2026-12-01_1558.md), [casos](../eval/casos_classificacao2.csv)). Mesmo prompt, regra e limites. 96 casos com as categorias exatas e 92 também com o subtipo certo, contra 96% e 94% da rodada 1. Dois falsos positivos de urgência, com confiança de 0,60 e 0,50. 100 chamadas, US$ 0,0159. Depois da execução, o gabarito da NX-089 e da NX-090 foi corrigido pela decisão 4 do guia, e o relatório foi recalculado a partir do `.jsonl`, sem nova chamada. Os totais não mudaram: a NX-089 passou a acerto e a NX-090 passou a erro, pelo `clinico_bloqueado` a mais. Com casos independentes, o acerto geral se manteve e o erro de subtipo nas perguntas de diagnóstico se repetiu. O falso positivo de urgência só apareceu nesta rodada, e o recall de urgência continua sem medida independente. Os erros das duas rodadas estão nas pendências da etapa 10.
- `pytest tests/ -q` = `1064 passed`, 15 deselected (`llm_real`), 1 warning conhecido (TestClient do Starlette), com o código do commit `54ac0bd`. black, isort e o pylint da CI passam em `app/`, e o `alembic check` não acusa diferença.
- CI mais recente: run `46702741921`, commit `54ac0bd`, sucesso, com os mesmos números.
- Critérios de pronto da etapa 7, conferidos em 2026-12-01. Toda mensagem `clinico_bloqueado` ou `urgencia` gera auditoria, inclusive com `human_mode`. A confiança abaixo do limite descarta a intenção, e a lista vazia é `ambiguo`. A prioridade é testada com todas as combinações, e os casos de [`pergs_bloqueadas.md`](./fake_clinic/pergs_bloqueadas.md) são testados. Com urgência, só a mensagem de urgência sai, também com `human_mode`, sem depender de resposta nem mudar o estado.

## O que o código garante

O que o código garante hoje, com a decisão de cada ponto:

- Isolamento entre clínicas por RLS, FORCE e policy `isolamento_tenant`, com cobertura conferida pelo catálogo ([ADR 0002](./decisions/0002-contas-de-banco.md)).
- FKs entre tabelas de clínica incluem `tenant_id` ([ADR 0007](./decisions/0007-fks-compostas-por-tenant.md)).
- Mensagens da mesma conversa processadas na ordem de chegada ([ADR 0005](./decisions/0005-ordem-por-conversa.md)) e sem processamento simultâneo (lock por conversa).
- Efeitos de um job confirmados uma vez só, junto com a conclusão do job ([ADR 0008](./decisions/0008-conclusao-atomica-do-job.md)).
- Transições de estado pelo grafo do [ADR 0003](./decisions/0003-grafo-de-transicoes.md).
- Erro permanente (`ConfiguracaoInvalida`, `MisturaDeTenants`) leva o job a `dead` na primeira falha, com log estruturado de erro. O texto de exceções não vai ao paciente (seções [7](./arquitetura/modelo-de-dados.md#7-modelo-de-dados) e [8.1](./arquitetura/fluxo-mensagem.md#81-mensagem-recebida) da arquitetura).
- O SDK da Anthropic só é criado em [`app/llm/fabrica.py`](../app/llm/fabrica.py), com `max_retries=0` e timeout de 60 s (5 s para a conexão), menor que o limite de órfão do job. Um teste confere os valores e varre `app/` atrás de outra criação do SDK ([ADR 0010](./decisions/0010-llmclient.md)).
- Gravações de agendamento do mesmo profissional em fila, pelo lock de transação da agenda, sem deadlock entre inserções concorrentes. `40P01` residual e `55P03` viram `ConcorrenciaNaAgenda`, sem erro cru do banco ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)).
- Senhas das roles aplicadas por script, sem passo manual ([ADR 0006](./decisions/0006-provisionamento-de-roles.md)).
