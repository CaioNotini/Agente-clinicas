# Agente Clínicas

Agente de IA que vai atender clínicas pelo WhatsApp: agendar, remarcar e cancelar consultas, enviar lembretes e responder dúvidas administrativas. Hoje é um projeto de estudo de baixo custo, com canal de terminal (CLI) e banco local, construído em etapas atrás das mesmas interfaces que o MVP vai usar.

**Status:** o estado real de cada etapa, as pendências e as evidências de teste ficam em [`docs/status.md`](docs/status.md). A sequência completa das etapas está em [`docs/etapas.md`](docs/etapas.md).

O que já funciona:

- schema multi-tenant com RLS por clínica,
- canal CLI que grava a mensagem e enfileira um job,
- worker que consome a fila na ordem de cada conversa,
- máquina de estados da conversa e lock por conversa,
- tabela de agendamentos com bloqueio de conflito de horário.

## Requisitos

- Python 3.12
- Docker com Docker Compose v2 (`docker compose`)
- Git

## Setup do zero

Os comandos abaixo rodam na raiz do repositório. Onde o comando muda entre sistemas, as duas formas aparecem.

1. Clone o repositório e entre na pasta.

   ```bash
   git clone <url-do-repositorio> Agente-clinicas
   cd Agente-clinicas
   ```

2. Crie e ative o ambiente virtual.

   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Linux e macOS
   source .venv/Scripts/activate    # Windows, Git Bash
   .venv\Scripts\Activate.ps1       # Windows, PowerShell
   ```

3. Instale as dependências.

   ```bash
   pip install -r requirements-dev.txt
   ```

4. Crie o `.env` a partir do exemplo, se ele ainda não existir. Os valores do exemplo são fictícios e servem para o ambiente local. Troque as senhas se quiser. O `.env` nunca vai para o Git.

   ```bash
   cp .env.example .env
   ```

5. Suba o banco e espere ele ficar saudável.

   ```bash
   docker compose up -d --wait
   ```

   O container cria o superusuário `DB_USER` e o banco `DB_NAME` só na primeira subida, com o volume vazio. Se mudar `DB_USER` ou `DB_PASSWORD` depois, recrie o volume com `docker compose down -v`.

6. Crie o schema e as roles.

   ```bash
   alembic upgrade head
   ```

7. Defina as senhas de `app_clinicas` e `worker_jobs` a partir do `.env`. As migrations criam essas roles sem senha. O comando pode ser repetido a qualquer momento.

   ```bash
   python -m scripts.definir_senhas
   ```

8. Instale os hooks de formatação do pre-commit (opcional, mas recomendado).

   ```bash
   pre-commit install
   ```

9. Rode os testes.

   ```bash
   pytest
   ```

## Como rodar

**Testes.** `pytest` roda a suíte inteira contra o banco do Docker. Para um diretório só, use `pytest tests/isolation`. Os testes de `tests/concurrency/` apagam os jobs `pending` e `processing` do banco antes de cada teste, então um job enfileirado à mão pelo CLI some quando a suíte roda.

**Saúde da API.** A API tem só a rota `/health`, que responde 200 quando o banco responde e 503 quando não responde.

```bash
uvicorn app.main:app --reload
# em outro terminal: curl http://localhost:8000/health
```

**Worker.** Consome a fila de jobs de todas as clínicas até ser interrompido com Ctrl+C. Para cada mensagem, trava a conversa e classifica a mensagem pela regra e, sem urgência na regra, pelo LLM. Com `human_mode` ativo, só a regra classifica, sem LLM. Com `urgencia` ou `clinico_bloqueado` na decisão, grava uma linha em `log_auditoria`. Com urgência, grava a mensagem fixa de urgência em `mensagens` como saída. Ela ainda não é entregue ao paciente, o que fica para a etapa 17. O estado da conversa não muda. O worker precisa de `LLM_MODEL` e `ANTHROPIC_API_KEY` no ambiente e não sobe sem elas. Cada mensagem que vai ao LLM é uma chamada paga à API.

```bash
python -m app.jobs.worker
```

**Formatação (pre-commit).** O [`.pre-commit-config.yaml`](.pre-commit-config.yaml) roda black e isort (`--profile black`) sobre `app/` antes de cada commit, com as mesmas versões da CI (black `23.12.0` e isort `5.13.2`). Depois de `pre-commit install`, o commit que tocar em `app/` é formatado e barrado se o código estava fora do padrão. Para rodar à mão em tudo, use `pre-commit run --all-files`. A CI continua conferindo o mesmo com `black --check` e `isort --check-only`, então o pre-commit é a primeira barreira, não a única.

**CLI.** Lê mensagens da entrada padrão, grava cada uma e enfileira o job. A clínica precisa existir. Para criar uma clínica fictícia, use o superusuário do `.env` (`DB_USER` e `DB_NAME`). Dentro do container o `psql` não pede senha.

```bash
docker compose exec postgres psql -U dev_admin -d agente_estudo -c "INSERT INTO clinicas (tenant_id, nome, ativo) VALUES (gen_random_uuid(), 'Clinica Ficticia', true) RETURNING tenant_id"

echo "quero marcar uma consulta" | python -m app.channels.cli --tenant <tenant_id> --telefone "(11) 90000-0000"
```

Com o worker rodando em outro terminal, o job enfileirado é processado.

## Estrutura de pastas

- `app/`: código da aplicação (canal, fila e worker, núcleo da conversa, agenda e banco).
- `migrations/`: migrations do Alembic, que criam o schema, as roles e o RLS.
- `scripts/`: comandos de setup e verificação usados pelo README e pela CI.
- `tests/`: testes de integração, concorrência e isolamento entre clínicas.
- `docs/`: documentação canônica, ADRs e diagnósticos. A entrada é [`docs/status.md`](docs/status.md).

## Decisões de arquitetura

A arquitetura está em [`docs/arquitetura.md`](docs/arquitetura.md). As decisões tomadas durante a implementação ficam nos ADRs:

- [0001: Alembic na raiz do repositório](docs/decisions/0001-alembic.md)
- [0002: Contas de banco](docs/decisions/0002-contas-de-banco.md)
- [0003: Grafo de transições entre estados da conversa](docs/decisions/0003-grafo-de-transicoes.md)
- [0004: Conflito de horário de agendamentos](docs/decisions/0004-conflito-de-horario.md)
- [0005: Ordem de processamento por conversa](docs/decisions/0005-ordem-por-conversa.md)
- [0006: Provisionamento das roles automatizadas](docs/decisions/0006-provisionamento-de-roles.md)
- [0007: FKs compostas com tenant_id](docs/decisions/0007-fks-compostas-por-tenant.md)
- [0008: Conclusão atômica do job](docs/decisions/0008-conclusao-atomica-do-job.md)
- [0009: Agendamento e handoff da etapa 5 sem presumir recepção](docs/decisions/0009-agendamento-handoff-etapa5.md)
- [0010: Contrato do LLMClient e SDK da Anthropic na versão 2026-10-21 da API](docs/decisions/0010-llmclient.md)
- [0011: Lock de agenda por profissional](docs/decisions/0011-lock-de-agenda-por-profissional.md)
- [0012: Saída da classificação](docs/decisions/0012-saida-da-classificacao.md)
- [0013: Conteúdo da auditoria](docs/decisions/0013-conteudo-da-auditoria.md)
- [0014: Configuração e informações administrativas da clínica](docs/decisions/0014-configuracao-da-clinica.md)
- [0015: Conteúdo da clínica no contexto, sem embeddings](docs/decisions/0015-conteudo-da-clinica-no-contexto.md)

## Variáveis de ambiente

Todas são obrigatórias. O `app/config.py` para com erro se faltar alguma. Os exemplos são fictícios.

Use `DB_HOST=127.0.0.1`, e não `localhost`. Em muitas máquinas `localhost` resolve primeiro para `::1` (IPv6). Se o container publicar a porta só em `127.0.0.1`, cada conexão espera o IPv6 cair antes de tentar o IPv4, o que trava a conexão e estoura o `connect_timeout`.

| Nome                 | Para que serve                                                                 | Exemplo fictício           |
| -------------------- | ------------------------------------------------------------------------------ | -------------------------- |
| `DB_HOST`            | Host do Postgres. Use `127.0.0.1`, não `localhost` (ver nota abaixo)           | `127.0.0.1`                |
| `DB_PORT`            | Porta do Postgres no host. O container expõe a 5432 nessa porta                | `5434`                     |
| `DB_NAME`            | Nome do banco                                                                  | `agente_estudo`            |
| `DB_USER`            | Superusuário criado pelo container. Usado só pelas migrations e pela administração | `dev_admin`            |
| `DB_PASSWORD`        | Senha de `DB_USER`                                                             | `senha-ficticia-admin`     |
| `APP_DB_USER`        | Conta da aplicação, sujeita ao RLS. Precisa ser exatamente `app_clinicas`      | `app_clinicas`             |
| `APP_DB_PASSWORD`    | Senha de `app_clinicas`, aplicada por `scripts/definir_senhas.py`              | `senha-ficticia-app`       |
| `WORKER_DB_USER`     | Conta do worker de jobs. Precisa ser exatamente `worker_jobs`                  | `worker_jobs`              |
| `WORKER_DB_PASSWORD` | Senha de `worker_jobs`, aplicada por `scripts/definir_senhas.py`               | `senha-ficticia-worker`    |

As senhas podem ter qualquer caractere, inclusive espaço. No `.env`, coloque entre aspas simples a senha que tiver `$` ou `#`, como `DB_PASSWORD='abc$def'`. Sem as aspas, o Docker Compose lê `$def` como variável, e um `#` depois de espaço vira comentário.

Os nomes `app_clinicas` e `worker_jobs` são os das roles criadas nas migrations. O script de senhas recusa outros valores. Detalhes no [ADR 0002](docs/decisions/0002-contas-de-banco.md) e no [ADR 0006](docs/decisions/0006-provisionamento-de-roles.md).

## Validação da etapa 7 com a API real

Tudo aqui chama a API paga da Anthropic e só roda com a aprovação do desenvolvedor, na implementação e na execução (regra 22 do [CLAUDE.md](CLAUDE.md)). A chave vem da variável de ambiente `ANTHROPIC_API_KEY`, os dados são fictícios e nada disso roda na CI. O resultado não muda o prompt nem os limites, que são calibrados na etapa 10. Como trava externa, vale definir um limite de gasto no workspace da chave, no Console da Anthropic.

**Smoke.** Roda o caminho completo da etapa 7 com o modelo real: regra, LLM, limites, decisão e montagem da auditoria. São 5 mensagens e 4 chamadas, sem banco.

```bash
pytest -m llm_real tests/llm_real/test_etapa7_smoke.py -v
```

**Ponta a ponta.** Injeta mensagens pelo caminho real do worker e confere o banco. São 4 chamadas ao LLM, até 3 tentativas cada. Os comandos usam o superusuário e o banco dos exemplos (`dev_admin` e `agente_estudo`). Troque pelos valores de `DB_USER` e `DB_NAME` do seu `.env`.

1. Suba o banco com `docker compose up -d` e `alembic upgrade head`.
2. Confira que a fila está vazia. O worker processa jobs de todas as clínicas, e um job antigo pendente custaria uma chamada. Não rode o `pytest` junto, porque os testes de concorrência apagam a fila.

   ```bash
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "SELECT tenant_id, status, count(*) FROM jobs WHERE status IN ('pending', 'processing') GROUP BY 1, 2"
   ```

   O resultado precisa vir vazio.
3. Crie a clínica fictícia e guarde o `tenant_id`, chamado de `<T>` abaixo.

   ```bash
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "INSERT INTO clinicas (tenant_id, nome, ativo) VALUES (gen_random_uuid(), 'Clinica E2E 7', true) RETURNING tenant_id"
   ```

4. Crie a conversa do contato `(00) 0000-0005` com `human_mode` ativo.

   ```bash
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "INSERT INTO conversas (tenant_id, contato_telefone, estado_conversa, human_mode) VALUES ('<T>', '(00) 0000-0005', 'idle', true)"
   ```

5. No terminal 1, suba o worker com `python -m app.jobs.worker`.
6. No terminal 2, mande uma mensagem por contato. O `PYTHONUTF8=1` faz os acentos chegarem certos ao CLI no Windows.

   ```bash
   export PYTHONUTF8=1
   echo "Qual o valor da consulta particular?" | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0001"
   echo "Posso tomar ibuprofeno junto com o antibiótico?" | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0002"
   echo "estou com dor no peito agora" | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0003"
   echo "Minha mãe ficou confusa de repente e um lado do corpo está fraco" | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0004"
   printf 'estou com dor no peito agora\nQual o valor da consulta particular?\n' | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0005"
   echo "Quero marcar uma consulta e quanto custa?" | python -m app.channels.cli --tenant <T> --telefone "(00) 0000-0006"
   ```

   | Contato | Esperado |
   | --- | --- |
   | `(00) 0000-0001` | Sem auditoria e sem saída. A classificação aparece só no log do worker, no evento `classificacao`. |
   | `(00) 0000-0002` | Auditoria `clinico_bloqueado`, com caminho `llm` e o modelo preenchido. Sem saída. |
   | `(00) 0000-0003` | Auditoria `urgencia` com caminho `regra_urgencia` e saída de urgência. Nenhum evento `llm_chamada` para esse job. |
   | `(00) 0000-0004` | Auditoria `urgencia` com caminho `llm` e saída de urgência. É a urgência que só o LLM vê. |
   | `(00) 0000-0005` | A urgência sai com caminho `regra_human_mode`. A administrativa não chama o LLM e não grava nada. |
   | `(00) 0000-0006` | Sem auditoria e sem saída. As duas intenções aparecem no evento `classificacao`. |

7. Confira o banco, com `<T>` no lugar do tenant.

   ```bash
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "SELECT status, count(*) FROM jobs WHERE tenant_id = '<T>' GROUP BY 1"
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "SELECT acao, dados->>'caminho' AS caminho, dados->'versao'->>'modelo' AS modelo, dados->>'mensagem_saida_id' AS saida FROM log_auditoria WHERE tenant_id = '<T>' ORDER BY id"
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "SELECT m.contato_telefone, left(m.conteudo, 40) FROM log_auditoria a JOIN mensagens m ON m.tenant_id = a.tenant_id AND m.id = a.dados->>'mensagem_saida_id' WHERE a.tenant_id = '<T>' AND m.direcao = 'saida'"
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "SELECT contato_telefone, estado_conversa, human_mode FROM conversas WHERE tenant_id = '<T>' ORDER BY 1"
   ```

   Todos os jobs ficam `done`. Cada `mensagem_saida_id` da auditoria aponta para uma saída do mesmo tenant. As conversas continuam `idle`, e só a `(00) 0000-0005` com `human_mode`. Pela conta da aplicação, outra clínica não vê nada:

   ```bash
   docker compose exec postgres psql -U app_clinicas -d agente_estudo -c "SELECT set_config('app.tenant_id', gen_random_uuid()::text, false)" -c "SELECT count(*) FROM log_auditoria" -c "SELECT count(*) FROM mensagens"
   ```

   As duas contagens precisam dar 0. Cada `-c` roda na mesma sessão, então o tenant fictício vale para as duas.
8. Pare o worker com Ctrl+C e apague os dados da clínica.

   ```bash
   docker compose exec postgres psql -U dev_admin -d agente_estudo -c "DELETE FROM log_auditoria WHERE tenant_id = '<T>'; DELETE FROM jobs WHERE tenant_id = '<T>'; DELETE FROM mensagens WHERE tenant_id = '<T>'; DELETE FROM conversas WHERE tenant_id = '<T>'; DELETE FROM clinicas WHERE tenant_id = '<T>'"
   ```

## Suíte de avaliação

A suíte completa é da etapa 10. A semente dela, criada na validação da etapa 7, está em `eval/`. O rótulo é comparado com a decisão, depois dos limites e da prioridade. O resultado não muda o prompt nem os limites, que são da etapa 10.

**Casos.** O arquivo [`eval/casos_classificacao.csv`](eval/casos_classificacao.csv) é escrito pelo desenvolvedor, com mensagens fictícias. Ele é UTF-8 e separado por `;`, com as colunas `id;mensagem;esperado;subtipo;fonte;observacao`. Uma mensagem com `;` vai entre aspas duplas, como o Excel grava.

- `esperado` traz as categorias da decisão esperada, separadas por `+`. Vazio significa `ambiguo`. Com urgência, a decisão só tem `urgencia`, então ela vai sozinha.
- `subtipo` é `pergunta` ou `sintoma`, só com `clinico_bloqueado`. Vazio não avalia o subtipo.
- Telefone só no padrão fictício `(00) 0000-0000`. O script recusa o arquivo com um número de cara real.

**Grupos de casos.** Quando a avaliação serve para ajustar um prompt, os casos ficam em dois grupos, ajuste e validação. As correções do prompt olham só o grupo de ajuste. O grupo de validação só é medido no final, depois das correções, para o prompt não decorar os casos. Um caso não muda de grupo depois de visto. A avaliação das dúvidas administrativas (tarefa 8.9) segue essa regra. A da classificação, na etapa 7, não ajustou o prompt e por isso não tem grupos.

**Simulação, sem custo.** Valida o arquivo, roda a regra e mostra quantos casos iriam ao LLM e o custo máximo. Nenhum cliente LLM é criado.

```bash
python -m eval.avaliar_classificacao
```

**Execução, paga e aprovada antes (regra 22).** O teto padrão é US$ 1,00 e 200 chamadas (`--teto-usd` e `--max-chamadas`). O script para antes da chamada que passaria do teto e no primeiro erro do LLM.

```bash
python -m eval.avaliar_classificacao --executar
```

O resultado vai para `eval/resultados/`. O resumo `.md` traz o modelo, as versões do prompt e da regra, os limites, o commit, o recall de urgência, as urgências detectadas só pelo LLM, os acertos por intenção e os casos errados. Ele entra no git. O `.jsonl`, com as confianças de cada caso, fica fora.

### Avaliação das respostas administrativas (tarefa 8.9)

A avaliação usa a clínica fictícia carregada no banco local, com tenant fixo. A carga é em dois passos: a conta de administração cria só a linha em `clinicas`, e a `app_clinicas` carrega o resto sob RLS. Ela pode rodar de novo sem duplicar.

```bash
python -m scripts.carregar_clinica_ficticia
```

**Casos.** O arquivo [`eval/casos_respostas.csv`](eval/casos_respostas.csv) tem as colunas `id;grupo;pergunta;esperado;deve_conter;nao_deve_conter;fonte;observacao`.

- `grupo` é `ajuste` ou `validacao`. Os 15 casos do FAQ foram divididos com a semente 20261202, cerca de um terço de cada tipo para validação.
- `esperado` é `resposta`, `parcial` ou `sem_informacao`.
- `deve_conter` e `nao_deve_conter` são termos separados por `|`, com alternativas separadas por `/`. A comparação ignora maiúsculas e acentos e olha só o texto do modelo.
- Uma observação com `[revisao manual]` tira o caso da conta automática e o lista no relatório para julgamento do desenvolvedor.

```bash
python -m eval.avaliar_respostas                          # simulação, sem custo
python -m eval.avaliar_respostas --executar               # grupo de ajuste (regra 22)
python -m eval.avaliar_respostas --executar --grupo validacao
```

O teto padrão é US$ 0,50 e 100 chamadas, com o cache contado a 1,25 do preço de entrada na gravação e a 0,1 na leitura. O resultado vai para `eval/resultados/respostas_*.md`, que entra no git, com o acerto, a invenção nas perguntas sem informação, os tokens de cache e o custo. O resultado da etapa 8 está em [verificacao.md](docs/verificacao.md).

## Diagrama do fluxo

A preencher na etapa 12.

## Decisões e tradeoffs

A preencher na etapa 12.

## Como evoluir para produção

A preencher na etapa 12.
