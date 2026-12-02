```
Papel: Especificação das etapas 0 a 7, já concluídas. Não recebe etapas novas.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

---

## Marco A: núcleo sem inteligência artificial

### Etapa 0: escopo e base fictícia

- **Depende de:** nenhuma.
- **Base:** D-25, D-27, Q-08 e Q-13.
- **Objetivo:** criar a clínica fictícia, as perguntas frequentes e a lista de perguntas que o agente nunca responde. Esse conteúdo é usado como conteúdo da clínica no contexto e como casos de teste.
- **Tarefas:**
  - 0.1 `clinica.md`, com profissionais, horários, convênios e regras de agendamento.
  - 0.2 `FAQ.md`, com cada pergunta marcada como `permitido` ou `sem_informacao`.
  - 0.3 `pergs_bloqueadas.md`, com conteúdo aprovado pelo desenvolvedor.
- **Código:** nenhum. Os arquivos ficam em [fake_clinic/](../fake_clinic/).
- **Critério de pronto:**
  - os três arquivos existem e seguem o cabeçalho de relações.
  - cada pergunta do FAQ tem categoria.
  - a lista de perguntas bloqueadas tem ao menos uma pergunta para `clinico_bloqueado` e uma para `urgencia`, incluindo uma forma indireta.
  - nenhum dado parece real.
- **Fora do escopo:** respostas clínicas. As mensagens fixas são revisadas na etapa 20.

### Etapa 1: repositório, Docker, health e CI

- **Depende de:** etapa 0.
- **Base:** seção 4 da [arquitetura](../arquitetura/componentes.md#4-stack).
- **Objetivo:** ter o repositório executável, com banco em Docker, rota de saúde, testes e integração contínua.
- **Tarefas:**
  - 1.1 `docker-compose.yml` com o Postgres.
  - 1.2 rota `GET /health`.
  - 1.3 testes com pytest.
  - 1.4 pipeline de CI.
- **Código:** `docker-compose.yml`, `app/main.py`, `tests/test_health.py`, `.github/workflows/ci.yml`.
- **Critério de pronto:** `/health` responde, os testes passam localmente e a pipeline passa no GitHub.
- **Fora do escopo:** banco com schema, que começa na etapa 2.

### Etapa 2: schema multi-tenant, RLS e isolamento

- **Depende de:** etapa 1.
- **Base:** D-02, D-03, D-04, D-05, D-14, D-26.
- **Objetivo:** criar todas as tabelas do modelo, com `tenant_id`, e garantir que uma clínica não lê nem altera dados de outra, mesmo com erro no código da aplicação.
- **Tarefas:**
  - 2.1 extensão pgvector, com imagem e migration.
  - 2.2 tabelas faltantes, em duas migrations.
  - 2.3 role do worker, com BYPASSRLS. Criada como `scheduler_service`, sem login, e substituída por `worker_jobs`, com login, conforme [ADR 0002](../decisions/0002-contas-de-banco.md).
  - 2.4 RLS, FORCE e policy `isolamento_tenant` em todas as tabelas com `tenant_id`.
  - 2.5 teste de isolamento com a conta da aplicação.
  - 2.6 separação de contas por papel, com a role `app_clinicas` criada por migration e a senha definida no CI a partir de secret.
- **Código:** `migrations/versions/`, `app/config.py`, `app/db/`, `tests/isolation/`.
- **Critério de pronto:**
  - cada migration sobe, desce e sobe de novo sem erro.
  - o schema tem as tabelas esperadas.
  - toda tabela com `tenant_id` tem RLS, FORCE e policy.
  - o teste de isolamento passa com a conta `app_clinicas`.
  - ao desligar o RLS de propósito, os testes de leitura e de escrita falham.
  - a pipeline passa no GitHub com a mesma imagem do Docker local.
- **Fora do escopo:** definição do tenant por rota HTTP, que começa na etapa 13.

### Etapa 3: canal CLI, fila de jobs e worker

- **Depende de:** etapa 2.
- **Base:** D-06, D-07, D-16 e seção 8.1 da [arquitetura](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida).
- **Objetivo:** receber mensagens pelo terminal, gravá-las e processá-las com um worker, sem inteligência artificial. Receber e processar são etapas separadas, ligadas pela fila no banco.
- **Tarefas:**
  - 3.1 canal CLI, implementando a interface `Channel`.
  - 3.2 gravação em `mensagens` e criação de job, com deduplicação pela chave primária.
  - 3.3 worker com `SKIP LOCKED`, controle de tentativas e status `dead`.
- **Código:** `app/channels/`, `app/jobs/`, `tests/concurrency/`.
- **Critério de pronto:**
  - teste com dois workers disputando o mesmo job, em que apenas um processa.
  - teste de mensagem duplicada, que não gera segundo processamento.
  - teste de job que vai para `dead` após as tentativas.
  - saída dos testes registrada no `status.md`.
- **Fora do escopo:** inteligência artificial (etapa 6) e WhatsApp (etapa 17).

### Etapa 4: motor de estados e lock por conversa

- **Depende de:** etapa 3.
- **Base:** D-07, D-08 e seção 8.1 da [arquitetura](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida).
- **Objetivo:** controlar o estado de cada conversa com transições explícitas, e impedir que duas mensagens da mesma conversa sejam processadas ao mesmo tempo.
- **Tarefas:**
  - 4.1 estados `idle`, `coletando_info`, `aguardando_confirmacao`, `escalada` e `encerrada`, com transições determinísticas.
  - 4.2 lock por conversa com `SELECT ... FOR UPDATE`.
  - 4.3 teste de mensagens seguidas da mesma conversa.
  - 4.4 escritas específicas de clínica feitas pelo worker passam por sessão `app_clinicas` com RLS, mantendo o filtro de `tenant_id` como segunda barreira, conforme [ADR 0002](../decisions/0002-contas-de-banco.md).
- **Código:** `app/core/`, `tests/concurrency/`.
- **Critério de pronto:** transições inválidas são rejeitadas, e o teste de mensagens seguidas não gera processamento fora de ordem nem duplicidade.
- **Fora do escopo:** classificação de intenção.

### Etapa 5: agendamento e handoff determinísticos

- **Depende de:** etapa 4.
- **Base:** D-11, D-17, D-29, seções [7](../arquitetura/modelo-de-dados.md#7-modelo-de-dados) e [8.4](../arquitetura/handoff.md#84-handoff-e-painel) da arquitetura, Q-20 a Q-24.
- **Objetivo:** agendar, remarcar e cancelar com regras em código, e registrar handoffs quando necessário.
- **Tarefas:**
  - 5.5 tabela `agendamentos`, executada antes da 5.1. Migration, classe no modelo, constraint EXCLUDE de conflito, policy `isolamento_tenant`, entrada em `TABELAS_TENANT` e cobertura nos testes de isolamento. Colunas e conflito no [ADR 0004](../decisions/0004-conflito-de-horario.md).
  - 5.1 interface `AgendaProvider` e implementação `AgendaPropria`.
  - 5.2 regras de conflito, duplicidade, antecedência e janela de cancelamento.
  - 5.3 criação, remarcação e cancelamento de agendamentos, e disponibilidade no `AgendaProvider` (item C3 do [plano de 2026-11-18](../arquivo/diagnosticos/2026-11-18-plano-rodada3.md)).
  - 5.4 abertura de handoff na tabela `handoffs`. Nesta etapa só grava, sem mudar o estado da conversa.
- **Código:** `migrations/versions/`, `app/db/models.py`, `app/agenda/`, `app/handoff/`, `tests/unit/`, `tests/integration/`, `tests/concurrency/`, `tests/isolation/`.
- **Critério de pronto:** cada regra tem teste unitário, incluindo os casos de borda, e um handoff gravado aparece no banco.
- **Fora do escopo:** notificação real ao responsável pelo atendimento humano configurado pela clínica, que começa na etapa 13.

---

## Marco B: inteligência artificial e lembretes

### Etapa 6: LLMClient com API direta

- **Depende de:** etapa 4.
- **Base:** D-12, D-13 e seção 6 da [arquitetura](../arquitetura/componentes.md#6-estrutura-do-código).
- **Objetivo:** chamar o modelo por uma interface única, registrando tokens e latência de cada chamada.
- **Tarefas:**
  - 6.1 interface `LLMClient`.
  - 6.2 implementação `AnthropicClient` com Claude Haiku.
  - 6.3 registro de tokens e latência no log estruturado.
  - 6.4 backoff no retry de jobs, porque retry imediato com chamada de IA gera rajada de custo.
- **Código:** `app/llm/`, `tests/unit/`.
- **Critério de pronto:** o formato de resposta é testado com dublê, e uma chamada real registra tokens e latência.
- **Atenção:** chamadas reais geram custo. Elas só são feitas com autorização prévia do desenvolvedor, conforme a regra 22 do [CLAUDE.md](../../CLAUDE.md) e o orçamento do estudo.
- **Fora do escopo:** Bedrock, que começa na etapa 16.

### Etapa 7: classificação, mensagens fixas e auditoria

- **Depende de:** etapas 5 e 6.
- **Base:** D-09, D-10, D-25, seções [8.1](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida) e [8.3](../arquitetura/escopo-clinico.md#83-escopo-clínico) da arquitetura, o [ADR 0012](../decisions/0012-saida-da-classificacao.md) e as decisões 13, 22, 23, 25 e 26 do [guia de respostas](../guias_respostas/guia_respostas.md).
- **Objetivo:** classificar cada mensagem com confiança, responder a casos clínicos e de urgência com texto fixo, e registrar tudo na auditoria.
- **Tarefas:**
  - 7.1 classificação por regra, como baseline, com a saída do [ADR 0012](../decisions/0012-saida-da-classificacao.md).
  - 7.2 classificação com LLM, retornando uma lista de intenções, cada uma com categoria e confiança. Com `urgencia` na lista, só a mensagem de urgência sai. `clinico_bloqueado` é tratado antes das demais intenções e tem as duas respostas da seção 8.3 da [arquitetura](../arquitetura/escopo-clinico.md#83-escopo-clínico). A saída é a mesma da 7.1, definida no [ADR 0012](../decisions/0012-saida-da-classificacao.md), que vem antes das duas tarefas.
  - 7.3 mensagens fixas de urgência, oferta de aviso depois da urgência, clínico bloqueado e oferta de atendimento. A de urgência traz o 192 ou o pronto-socorro e o CVV (188). Nesta tarefa entram os textos padrão. O texto por clínica depende do ADR de configuração da clínica.
  - 7.4 registro em `log_auditoria`.
  - 7.5 urgência verificada antes do `human_mode` (seção 8.1 da [arquitetura](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida)). Só a mensagem fixa de urgência sai, sem a oferta de aviso e sem mudar o estado da conversa. Executada depois da 7.3 e da 7.4, porque usa a mensagem fixa e a auditoria. A oferta, a transição e o descarte da ação pendente ficam na tarefa 9.5, porque a ação pendente só existe a partir da etapa 9.
- **Código:** `app/classification/`, `app/auditoria/`, `tests/unit/`.
- **Critério de pronto:**
  - toda mensagem `clinico_bloqueado` ou `urgencia` gera registro de auditoria.
  - confiança abaixo do limite da categoria resulta no descarte da intenção, e a lista vazia resulta em `ambiguo` ([ADR 0012](../decisions/0012-saida-da-classificacao.md)).
  - a função de prioridade é testada com todas as combinações de categorias do ADR 0012.
  - os casos da lista de perguntas bloqueadas são testados.
  - com `urgencia` na lista de intenções, só a mensagem de urgência sai, e `clinico_bloqueado` é tratado antes das demais intenções.
  - a mensagem de urgência sai também numa conversa com `human_mode` ativo, verificado por teste.
  - a mensagem de urgência não depende de nenhuma resposta do paciente e não muda o estado da conversa nesta etapa, verificado por teste.
- **Fora do escopo:** revisão clínica das mensagens fixas, que acontece na etapa 20.
- **Resumo do fechamento, movido do status.md em 2026-12-02:**
  - **O que entrega.** Cada mensagem recebida é classificada pela regra e, sem urgência na regra, pelo LLM, numa lista de intenções com origem e confiança. Uma função pura decide a ordem de tratamento ([ADR 0012](../decisions/0012-saida-da-classificacao.md)). As quatro mensagens fixas têm texto padrão, sem variáveis, em [`fixas.py`](../../app/mensagens/fixas.py). Toda mensagem tratada como `urgencia` ou `clinico_bloqueado` gera uma linha em `log_auditoria`, sem o texto nem o telefone ([ADR 0013](../decisions/0013-conteudo-da-auditoria.md)). A urgência é verificada antes do `human_mode`, e com `human_mode` ativo só a regra classifica, sem LLM.
  - **A mensagem de urgência é gravada, mas não é entregue.** Ela é gravada em `mensagens` como saída, na mesma transação do job. Nenhuma mensagem chega ao paciente até a etapa 17, que liga a entrega pelo canal (revisão de 2026-12-01 do [ADR 0008](../decisions/0008-conclusao-atomica-do-job.md)).
  - **Decisões principais.** A regra roda primeiro e, com urgência, o LLM não é chamado. Erro permanente do LLM e saída inválida levam ao resultado da regra. Os limites de confiança são 0,5 para `urgencia` e `clinico_bloqueado` e 0,7 para as demais. A auditoria guarda o `mensagem_id`, o caminho e a versão da regra, do prompt e do modelo. Saída e auditoria ficam na mesma transação da conclusão do job, e o id da saída é determinístico por entrada e tipo. Os detalhes estão nas revisões dos ADRs [0012](../decisions/0012-saida-da-classificacao.md), [0013](../decisions/0013-conteudo-da-auditoria.md) e [0008](../decisions/0008-conclusao-atomica-do-job.md).
  - **O que ficou para outras etapas.** A mensagem de clínico bloqueado, as ofertas e as transições de estado ficam para a 9.5. O contexto das respostas curtas fica para a 9. A calibração dos limites e o recall ficam para a 10. A entrega pelo canal fica para a 17. A revisão clínica dos textos fica para a 20.5.
  - **Validação.** As chamadas reais ao LLM na etapa foram os testes da 7.2, o smoke da etapa 7 e a avaliação da classificação, executada em duas rodadas, com os resultados em "O que está verificado". O roteiro de ponta a ponta com a API real está implementado e ainda não foi executado, detalhado no [README](../../README.md#validação-da-etapa-7-com-a-api-real).
  - 2026-12-01: etapa 7 fechada, com os critérios de pronto conferidos. As quatro pendências marcadas com 7 foram reetiquetadas: o A4 junto com o grant da `worker_jobs` vai para a 12, o B15 também para a 12, o C4 para a 9.5 e o esforço de raciocínio do LLM para a 10.
