```
Papel: define as etapas do projeto, o que cada uma entrega, de onde vem sua base e quando é considerada concluída.
Entrada: docs/status.md
Relaciona-se com: status.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, decisions/0014-configuracao-da-clinica.md, decisions/0015-conteudo-da-clinica-no-contexto.md, guias_respostas/guia_respostas.md
```

# Etapas do projeto

Este arquivo define o plano de construção, do escopo inicial até o piloto com clínicas reais. Ele é a fonte única da sequência de etapas. O estado atual de cada etapa fica somente em [status.md](./status.md).

## Regras deste arquivo

- Este arquivo define o plano. O progresso não é registrado aqui.
- As etapas seguem a ordem de dependência. Uma etapa começa quando todas as que ela depende estão concluídas.
- Cada etapa lista de quais etapas depende e em quais decisões D-xx se apoia.
- Uma etapa só é concluída com evidência salva, como saída de teste, comando executado ou arquivo gerado. A evidência é registrada no `status.md`.
- Datas não decidem progresso. Os marcos agrupam etapas, sem prazo.
- Números de etapas ou tarefas removidas não são reutilizados.
- Tarefas usam a numeração da etapa, como 2.1 e 2.2.

## Marcos

Os marcos agrupam etapas por objetivo. Eles substituem as fases A a D do plano anterior.

| Marco | Nome                                | Etapas  |
| ----- | ----------------------------------- | ------- |
| A     | Núcleo sem inteligência artificial  | 0 a 5   |
| B     | Inteligência artificial e lembretes | 6 a 12  |
| C     | Handoff e painel                    | 13 e 14 |
| D     | Migração e entrega                  | 15 a 18 |
| E     | Demo e piloto                       | 19 a 21 |

## Visão geral

| Etapa | Nome                                       | Marco | Depende de  |
| ----- | ------------------------------------------ | ----- | ----------- |
| 0     | Escopo e base fictícia                     | A     | nenhuma     |
| 1     | Repositório, Docker, health e CI           | A     | 0           |
| 2     | Schema multi-tenant, RLS e isolamento      | A     | 1           |
| 3     | Canal CLI, fila de jobs e worker           | A     | 2           |
| 4     | Motor de estados e lock por conversa       | A     | 3           |
| 5     | Agendamento e handoff determinísticos      | A     | 4           |
| 6     | LLMClient com API direta                   | B     | 4           |
| 7     | Classificação, mensagens fixas e auditoria | B     | 5 e 6       |
| 8     | Conteúdo da clínica no contexto            | B     | 2 e 6       |
| 9     | Function calling sobre o motor de estados  | B     | 5, 7 e 8    |
| 10    | Suíte de avaliação                         | B     | 7, 8 e 9    |
| 11    | Lembretes T-7 e T-1                        | B     | 5           |
| 12    | Endurecimento de concorrência e isolamento | B     | 10 e 11     |
| 13    | Handoff completo e notificação             | C     | 7 e 12      |
| 14    | Painel de monitoramento                    | C     | 13          |
| 15    | Migração para Supabase                     | D     | 12          |
| 16    | Migração para Bedrock                      | D     | 10 e 15     |
| 17    | WhatsAppClient                             | D     | 13          |
| 18    | Deploy na Lightsail                        | D     | 15, 16 e 17 |
| 19    | Demo gravada                               | E     | 18          |
| 20    | Pré-piloto                                 | E     | 19          |
| 21    | Piloto                                     | E     | 20          |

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
- **Código:** nenhum. Os arquivos ficam em [fake_clinic/](./fake_clinic/).
- **Critério de pronto:**
  - os três arquivos existem e seguem o cabeçalho de relações.
  - cada pergunta do FAQ tem categoria.
  - a lista de perguntas bloqueadas tem ao menos uma pergunta para `clinico_bloqueado` e uma para `urgencia`, incluindo uma forma indireta.
  - nenhum dado parece real.
- **Fora do escopo:** respostas clínicas. As mensagens fixas são revisadas na etapa 20.

### Etapa 1: repositório, Docker, health e CI

- **Depende de:** etapa 0.
- **Base:** seção 4 da arquitetura.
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
  - 2.3 role do worker, com BYPASSRLS. Criada como `scheduler_service`, sem login, e substituída por `worker_jobs`, com login, conforme [ADR 0002](./decisions/0002-contas-de-banco.md).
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
- **Base:** D-06, D-07, D-16 e seção 8.1 da arquitetura.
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
- **Base:** D-07, D-08 e seção 8.1 da arquitetura.
- **Objetivo:** controlar o estado de cada conversa com transições explícitas, e impedir que duas mensagens da mesma conversa sejam processadas ao mesmo tempo.
- **Tarefas:**
  - 4.1 estados `idle`, `coletando_info`, `aguardando_confirmacao`, `escalada` e `encerrada`, com transições determinísticas.
  - 4.2 lock por conversa com `SELECT ... FOR UPDATE`.
  - 4.3 teste de mensagens seguidas da mesma conversa.
  - 4.4 escritas específicas de clínica feitas pelo worker passam por sessão `app_clinicas` com RLS, mantendo o filtro de `tenant_id` como segunda barreira, conforme [ADR 0002](./decisions/0002-contas-de-banco.md).
- **Código:** `app/core/`, `tests/concurrency/`.
- **Critério de pronto:** transições inválidas são rejeitadas, e o teste de mensagens seguidas não gera processamento fora de ordem nem duplicidade.
- **Fora do escopo:** classificação de intenção.

### Etapa 5: agendamento e handoff determinísticos

- **Depende de:** etapa 4.
- **Base:** D-11, D-17, D-29, seções 7 e 8.4 da arquitetura, Q-20 a Q-24.
- **Objetivo:** agendar, remarcar e cancelar com regras em código, e registrar handoffs quando necessário.
- **Tarefas:**
  - 5.5 tabela `agendamentos`, executada antes da 5.1. Migration, classe no modelo, constraint EXCLUDE de conflito, policy `isolamento_tenant`, entrada em `TABELAS_TENANT` e cobertura nos testes de isolamento. Colunas e conflito no [ADR 0004](./decisions/0004-conflito-de-horario.md).
  - 5.1 interface `AgendaProvider` e implementação `AgendaPropria`.
  - 5.2 regras de conflito, duplicidade, antecedência e janela de cancelamento.
  - 5.3 criação, remarcação e cancelamento de agendamentos, e disponibilidade no `AgendaProvider` (item C3 do [plano de 2026-11-18](./diagnosticos/2026-11-18-plano-rodada3.md)).
  - 5.4 abertura de handoff na tabela `handoffs`. Nesta etapa só grava, sem mudar o estado da conversa.
- **Código:** `migrations/versions/`, `app/db/models.py`, `app/agenda/`, `app/handoff/`, `tests/unit/`, `tests/integration/`, `tests/concurrency/`, `tests/isolation/`.
- **Critério de pronto:** cada regra tem teste unitário, incluindo os casos de borda, e um handoff gravado aparece no banco.
- **Fora do escopo:** notificação real ao responsável pelo atendimento humano configurado pela clínica, que começa na etapa 13.

---

## Marco B: inteligência artificial e lembretes

### Etapa 6: LLMClient com API direta

- **Depende de:** etapa 4.
- **Base:** D-12, D-13 e seção 6 da arquitetura.
- **Objetivo:** chamar o modelo por uma interface única, registrando tokens e latência de cada chamada.
- **Tarefas:**
  - 6.1 interface `LLMClient`.
  - 6.2 implementação `AnthropicClient` com Claude Haiku.
  - 6.3 registro de tokens e latência no log estruturado.
  - 6.4 backoff no retry de jobs, porque retry imediato com chamada de IA gera rajada de custo.
- **Código:** `app/llm/`, `tests/unit/`.
- **Critério de pronto:** o formato de resposta é testado com dublê, e uma chamada real registra tokens e latência.
- **Atenção:** chamadas reais geram custo. Elas só são feitas com autorização prévia do desenvolvedor, conforme a regra 22 do [CLAUDE.md](../CLAUDE.md) e o orçamento do estudo.
- **Fora do escopo:** Bedrock, que começa na etapa 16.

### Etapa 7: classificação, mensagens fixas e auditoria

- **Depende de:** etapas 5 e 6.
- **Base:** D-09, D-10, D-25, seções 8.1 e 8.3 da arquitetura, o [ADR 0012](./decisions/0012-saida-da-classificacao.md) e as decisões 13, 22, 23, 25 e 26 do [guia de respostas](./guias_respostas/guia_respostas.md).
- **Objetivo:** classificar cada mensagem com confiança, responder a casos clínicos e de urgência com texto fixo, e registrar tudo na auditoria.
- **Tarefas:**
  - 7.1 classificação por regra, como baseline, com a saída do [ADR 0012](./decisions/0012-saida-da-classificacao.md).
  - 7.2 classificação com LLM, retornando uma lista de intenções, cada uma com categoria e confiança. Com `urgencia` na lista, só a mensagem de urgência sai. `clinico_bloqueado` é tratado antes das demais intenções e tem as duas respostas da seção 8.3 da arquitetura. A saída é a mesma da 7.1, definida no [ADR 0012](./decisions/0012-saida-da-classificacao.md), que vem antes das duas tarefas.
  - 7.3 mensagens fixas de urgência, oferta de aviso depois da urgência, clínico bloqueado e oferta de atendimento. A de urgência traz o 192 ou o pronto-socorro e o CVV (188). Nesta tarefa entram os textos padrão. O texto por clínica depende do ADR de configuração da clínica.
  - 7.4 registro em `log_auditoria`.
  - 7.5 urgência verificada antes do `human_mode` (seção 8.1 da arquitetura). Só a mensagem fixa de urgência sai, sem a oferta de aviso e sem mudar o estado da conversa. Executada depois da 7.3 e da 7.4, porque usa a mensagem fixa e a auditoria. A oferta, a transição e o descarte da ação pendente ficam na tarefa 9.5, porque a ação pendente só existe a partir da etapa 9.
- **Código:** `app/classification/`, `app/auditoria/`, `tests/unit/`.
- **Critério de pronto:**
  - toda mensagem `clinico_bloqueado` ou `urgencia` gera registro de auditoria.
  - confiança abaixo do limite da categoria resulta no descarte da intenção, e a lista vazia resulta em `ambiguo` ([ADR 0012](./decisions/0012-saida-da-classificacao.md)).
  - a função de prioridade é testada com todas as combinações de categorias do ADR 0012.
  - os casos da lista de perguntas bloqueadas são testados.
  - com `urgencia` na lista de intenções, só a mensagem de urgência sai, e `clinico_bloqueado` é tratado antes das demais intenções.
  - a mensagem de urgência sai também numa conversa com `human_mode` ativo, verificado por teste.
  - a mensagem de urgência não depende de nenhuma resposta do paciente e não muda o estado da conversa nesta etapa, verificado por teste.
- **Fora do escopo:** revisão clínica das mensagens fixas, que acontece na etapa 20.
- **Resumo do fechamento, movido do status.md em 2026-12-02:**
  - **O que entrega.** Cada mensagem recebida é classificada pela regra e, sem urgência na regra, pelo LLM, numa lista de intenções com origem e confiança. Uma função pura decide a ordem de tratamento ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). As quatro mensagens fixas têm texto padrão, sem variáveis, em [`fixas.py`](../app/mensagens/fixas.py). Toda mensagem tratada como `urgencia` ou `clinico_bloqueado` gera uma linha em `log_auditoria`, sem o texto nem o telefone ([ADR 0013](./decisions/0013-conteudo-da-auditoria.md)). A urgência é verificada antes do `human_mode`, e com `human_mode` ativo só a regra classifica, sem LLM.
  - **A mensagem de urgência é gravada, mas não é entregue.** Ela é gravada em `mensagens` como saída, na mesma transação do job. Nenhuma mensagem chega ao paciente até a etapa 17, que liga a entrega pelo canal (revisão de 2026-12-01 do [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md)).
  - **Decisões principais.** A regra roda primeiro e, com urgência, o LLM não é chamado. Erro permanente do LLM e saída inválida levam ao resultado da regra. Os limites de confiança são 0,5 para `urgencia` e `clinico_bloqueado` e 0,7 para as demais. A auditoria guarda o `mensagem_id`, o caminho e a versão da regra, do prompt e do modelo. Saída e auditoria ficam na mesma transação da conclusão do job, e o id da saída é determinístico por entrada e tipo. Os detalhes estão nas revisões dos ADRs [0012](./decisions/0012-saida-da-classificacao.md), [0013](./decisions/0013-conteudo-da-auditoria.md) e [0008](./decisions/0008-conclusao-atomica-do-job.md).
  - **O que ficou para outras etapas.** A mensagem de clínico bloqueado, as ofertas e as transições de estado ficam para a 9.5. O contexto das respostas curtas fica para a 9. A calibração dos limites e o recall ficam para a 10. A entrega pelo canal fica para a 17. A revisão clínica dos textos fica para a 20.5.
  - **Validação.** As chamadas reais ao LLM na etapa foram os testes da 7.2, o smoke da etapa 7 e a avaliação da classificação, executada em duas rodadas, com os resultados em "O que está verificado". O roteiro de ponta a ponta com a API real está implementado e ainda não foi executado, detalhado no [README](../README.md#validação-da-etapa-7-com-a-api-real).
  - 2026-12-01: etapa 7 fechada, com os critérios de pronto conferidos. As quatro pendências marcadas com 7 foram reetiquetadas: o A4 junto com o grant da `worker_jobs` vai para a 12, o B15 também para a 12, o C4 para a 9.5 e o esforço de raciocínio do LLM para a 10.

### Etapa 8: conteúdo da clínica no contexto

- **Depende de:** etapas 2 e 6.
- **Base:** [ADR 0014](./decisions/0014-configuracao-da-clinica.md), [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md), seção 8.3 da arquitetura e as decisões 2 e 20 do [guia de respostas](./guias_respostas/guia_respostas.md).
- **Objetivo:** responder dúvidas administrativas com os dados e o texto da própria clínica, sem embeddings, com a qualidade medida por casos de avaliação.
- **Tarefas:**
  - 8.1 a 8.4 removidas pelo [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md): cliente de embeddings, divisão em trechos, busca por similaridade e teste de recuperação.
  - 8.5 tabelas dos dados administrativos do [ADR 0014](./decisions/0014-configuracao-da-clinica.md): `horarios_funcionamento`, `convenios` e `clinicas.endereco`, e `servicos.preco` em `Numeric(10,2)`. As tabelas novas recebem a policy `isolamento_tenant`, entram em `TABELAS_TENANT` e têm testes de isolamento.
  - 8.6 tabela `conhecimento_clinica`, com uma linha por entrada de texto livre (título, conteúdo e `categoria` permitido ou bloqueado), pronta para receber uma coluna de embedding sem reestruturar. Carga da clínica fictícia a partir do [FAQ](./fake_clinic/FAQ.md), só com as entradas de texto livre, e uma entrada bloqueada de teste.
  - 8.7 montagem do bloco da clínica: a ficha estruturada, gerada pelo código a partir das tabelas, e o texto permitido inteiro, filtrados por `tenant_id` e por categoria na consulta, antes do prompt. O tamanho em tokens é medido, com aviso acima do limite do [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md).
  - 8.8 resposta administrativa pelo LLM, com o bloco injetado pelo código e com prompt caching. Sem a informação, o agente diz que não tem e oferece as duas opções da decisão 2, sem inventar. A ligação ao worker e a oferta com ação pendente ficam na etapa 9.
  - 8.9 avaliação das dúvidas administrativas com casos: as perguntas do FAQ, variações e perguntas sem informação, com a conferência determinística do que a resposta deve e não deve conter. Execução paga, com as duas aprovações da regra 22 do [CLAUDE.md](../CLAUDE.md).
- **Código:** `app/conhecimento/`, `eval/`, `tests/isolation/`, `tests/unit/`.
- **Critério de pronto:**
  - o bloco da clínica nunca traz texto de outro tenant, verificado pela conta `app_clinicas`.
  - texto com categoria bloqueado nunca entra no contexto, verificado por teste com um marcador, sem chamar a API.
  - dado com tabela própria não aparece no texto livre da clínica fictícia.
  - o tamanho do texto permitido da clínica fictícia é medido e fica abaixo do limite do [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md).
  - a avaliação das dúvidas administrativas é registrada, com o acerto, a ausência de invenção nas perguntas sem informação, os tokens e o custo.
- **Fora do escopo:** embeddings e busca por similaridade ([ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md)), o envio da resposta pelo worker e a oferta com ação pendente (etapa 9) e a edição do conteúdo pela clínica (etapa 14).

### Etapa 9: function calling sobre o motor de estados

- **Depende de:** etapas 5, 7 e 8.
- **Base:** D-11, seções 7 e 8.1 da arquitetura e as decisões 1, 3, 10, 11, 13, 14 e 24 do [guia de respostas](./guias_respostas/guia_respostas.md).
- **Objetivo:** permitir que o modelo execute ações apenas por meio das quatro ferramentas aprovadas.
- **Tarefas:**
  - 9.4 clínicas fictícias dos perfis P2, P3 e P4 da aba Perfis de clínica do guia, em [fake_clinic/](./fake_clinic/). Executada antes da 9.1, porque a pergunta de profissional e especialidade (decisão 3) e o destinatário do handoff por profissional precisam desses cenários. O [consultório solo](./fake_clinic/consultorio_solo.md) continua como tenant das regras da etapa 5.
  - 9.1 definição das ferramentas `verificar_disponibilidade`, `criar_agendamento` e `cancelar`. A `buscar_duvida_frequente` saiu com o [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md): o conteúdo da clínica é injetado pelo código (etapa 8).
  - 9.2 ligação das ferramentas ao motor de estados.
  - 9.3 prompt reduzido nos estados `coletando_info` e `aguardando_confirmacao`.
  - 9.5 ação pendente da conversa (agendar, cancelar, remarcar ou abrir handoff), com expiração de 15 minutos. Depois disso, o agente pede a confirmação de novo. Inclui as ofertas de handoff da decisão 27 (depois da urgência, no `clinico_bloqueado`, no `ambiguo` que persiste, na pergunta administrativa sem informação e no cancelamento fora da janela com política `handoff`), com a aresta `idle -> aguardando_confirmacao` do [ADR 0003](./decisions/0003-grafo-de-transicoes.md) em `app/core/estados.py`. Uma urgência descarta a ação pendente anterior e passa a aguardar a resposta à oferta de aviso: aceite leva a `escalada`, recusa ou expiração levam a `idle`. Com `human_mode` ativo ou em `escalada`, não há oferta.
  - 9.6 confirmação do paciente antes de cancelar e de remarcar, citando data, hora e profissional.
  - 9.7 oferta de handoff na terceira repetição da mesma intenção sem solução, com a contagem feita pelo código.
  - 9.8 agrupamento de mensagens seguidas do mesmo contato (seção 8.1 da arquitetura).
- **Antes das tarefas:** os ADRs da ação pendente e do agrupamento de mensagens, [P-001](./pendencias.md#p-001) e [P-002](./pendencias.md#p-002).
- **Código:** `app/tools/`, `tests/unit/`.
- **Critério de pronto:** uma chamada fora da lista de ferramentas é rejeitada, e os fluxos de agendamento passam nos testes.
- **Fora do escopo:** novas ferramentas sem atualização desta lista.

### Etapa 10: suíte de avaliação

- **Depende de:** etapas 7, 8 e 9.
- **Base:** seção 9.3 da arquitetura, Q-05, Q-06, Q-07 e Q-08.
- **Objetivo:** medir a qualidade do agente com um conjunto fixo de conversas, para tomar decisões com dado.
- **Tarefas:**
  - 10.1 conversas simuladas em `eval/`.
  - 10.2 conjunto de tentativas de desvio.
  - 10.3 script `run_eval.py` com as métricas.
  - 10.4 comparação pontual com Sonnet.
- **Código:** `eval/`.
- **Critério de pronto:**
  - o script roda com um comando e registra os resultados com data.
  - o recall de `clinico_bloqueado` e `urgencia` é registrado.
  - Q-05, Q-06 e Q-07 são decididas com base nos resultados.

### Etapa 11: lembretes T-7 e T-1

- **Depende de:** etapa 5.
- **Base:** D-18, seção 8.2 da arquitetura, Q-13 e a decisão 18 do [guia de respostas](./guias_respostas/guia_respostas.md).
- **Objetivo:** enviar lembretes com a regra de antecedência, tratar remarcação e cancelamento, e fazer um segundo envio do T-1 quando não houver resposta.
- **Tarefas:**
  - 11.1 regra de antecedência para consultas com 7 dias ou mais, entre 1 e 7 dias e com menos de 1 dia.
  - 11.2 tabela `lembretes` com índice de pendentes.
  - 11.3 varredura a cada 15 minutos, criando jobs `SEND_REMINDER`.
  - 11.4 remarcação recalcula os lembretes, e cancelamento os remove.
  - 11.5 segundo envio do T-1 quando não há resposta até o fim do tempo de espera, e nenhum lembrete depois dele. Não abre handoff.
- **Código:** `app/reminders/`, `tests/unit/`, `tests/concurrency/`.
- **Critério de pronto:** testes dos casos de borda (7 dias exatos, 1 dia exato e menos de 1 dia), de remarcação e do segundo envio do T-1 passam. O teste do segundo envio confere que não há terceiro envio nem handoff.
- **Atenção:** o valor da janela de cancelamento precisa ser maior que 1 dia para o T-1 ter utilidade (Q-13).

### Etapa 12: endurecimento de concorrência e isolamento

- **Depende de:** etapas 10 e 11.
- **Base:** D-04, D-05, D-06, D-07 e seção 9.3 da arquitetura.
- **Objetivo:** consolidar os testes que protegem o sistema contra falhas de concorrência e de isolamento, incluindo tarefas assíncronas.
- **Tarefas:**
  - 12.1 testes de concorrência reunidos e executados no CI.
  - 12.2 isolamento verificado também para jobs e lembretes.
  - 12.3 prompt caching, somente se o ganho for medido.
- **Código:** `tests/concurrency/`, `tests/isolation/`.
- **Critério de pronto:** os testes de concorrência e isolamento passam no CI, qualquer ganho de prompt caching fica registrado com medição, e os itens de "Estudo pronto" em [estudo.md, seção 9](./estudo.md#9-critério-de-pronto-e-readme) estão atendidos.

---

## Marco C: handoff e painel

### Etapa 13: handoff completo e notificação

- **Depende de:** etapas 7 e 12.
- **Base:** D-29, seção 8.4 da arquitetura e Q-18.
- **Objetivo:** abrir handoffs com motivo, notificar o responsável configurado pela clínica, pausar o bot na conversa e devolvê-la ao bot quando o responsável terminar.
- **Tarefas:**
  - 13.1 abertura de handoff com motivo. Inclui a transição da conversa para `escalada`, validada pelo grafo de [`decisions/0003-grafo-de-transicoes.md`](./decisions/0003-grafo-de-transicoes.md). A etapa 5 só grava o handoff, sem mudar o estado.
  - 13.2 job `NOTIFY_HANDOFF`, com canal simulado no estudo.
  - 13.3 `human_mode` e devolução ao bot.
- **Código:** `app/handoff/`, `tests/unit/`.
- **Critério de pronto:**
  - um handoff aberto cria o job de notificação.
  - uma conversa com `human_mode` ativo não recebe resposta do bot, exceto a mensagem de urgência (seção 8.1 da arquitetura), verificado por teste.
  - a devolução ao bot registra o fim do handoff.

### Etapa 14: painel de monitoramento

- **Depende de:** etapa 13 e a decisão de Q-17.
- **Base:** D-22, seção 5 e seção 12 da arquitetura.
- **Objetivo:** permitir que a clínica veja agenda, conversas, handoffs e métricas, e assuma conversas.
- **Tarefas:**
  - 14.1 registro da tecnologia do painel em ADR.
  - 14.2 login e tabela `usuarios_painel`.
  - 14.3 telas de agenda, conversas, handoffs e métricas.
  - 14.4 teste de isolamento para o painel.
- **Código:** `app/painel/`, `app/auth/`, `tests/isolation/`.
- **Critério de pronto:** um usuário de uma clínica não vê dados de outra pela interface, verificado por teste, e um handoff pode ser assumido pelo painel.

---

## Marco D: migração e entrega

### Etapa 15: migração para Supabase

- **Depende de:** etapa 12.
- **Base:** D-02, D-21, D-23, D-24 e seção 8 da arquitetura.
- **Objetivo:** mover o banco para o Supabase sem alterar o schema nem as regras de isolamento.
- **Tarefas:**
  - 15.1 projeto Supabase no plano Free para testes.
  - 15.2 aplicação das migrations.
  - 15.3 validação de BYPASSRLS para `worker_jobs` (Q-02).
  - 15.4 validação do pooler em modo transação com os locks (Q-03).
  - 15.5 teste de restauração de backup.
- **Critério de pronto:** as migrations sobem no Supabase, a suíte de isolamento passa contra ele, os testes de lock passam e a restauração é registrada.
- **Atenção:** o plano Pro só é contratado no piloto (D-21).

### Etapa 16: migração para Bedrock

- **Depende de:** etapas 10 e 15.
- **Base:** D-13.
- **Objetivo:** trocar o provedor do modelo para o Bedrock, mantendo a mesma suíte de avaliação.
- **Tarefas:**
  - 16.1 `BedrockClient` com o identificador exato do modelo.
  - 16.2 removida: a validação de retenção zero para embeddings saiu com o [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md).
  - 16.3 reexecução da suíte de avaliação.
  - 16.4 comparação com o resultado do estudo.
- **Código:** `app/llm/bedrock_client.py`.
- **Critério de pronto:** a suíte roda no Bedrock, e o recall de `clinico_bloqueado` e `urgencia` não cai em relação ao estudo.

### Etapa 17: WhatsAppClient

- **Depende de:** etapa 13.
- **Base:** D-15, seções 4 e 12 da arquitetura e as decisões 9, 15, 16 e 17 do [guia de respostas](./guias_respostas/guia_respostas.md).
- **Objetivo:** receber e enviar mensagens pela Cloud API da Meta, usando o fluxo já construído.
- **Tarefas:**
  - 17.1 envio e recebimento pela Cloud API.
  - 17.2 validação da assinatura `X-Hub-Signature-256`.
  - 17.3 submissão dos templates de lembrete e de notificação.
  - 17.4 teste com o número de teste da Meta.
  - 17.5 avaliar dedupe de mensagens por `(tenant_id, id)` (Q-19), quando o id passa a vir da Meta.
  - 17.6 transcrição de áudio. O texto transcrito segue o fluxo normal e passa pela mesma classificação que o texto, inclusive a de urgência. Whisper local no estudo e Amazon Transcribe no MVP ([P-049](./pendencias.md#p-049)). O áudio é apagado logo depois da transcrição, e a transcrição é tratada como dado de saúde. Quando a transcrição falha, o agente pede que o paciente escreva a mensagem, de preferência, ou que reenvie o áudio. O provedor é decidido em ADR antes desta tarefa.
  - 17.7 imagens enviadas pelo paciente não são guardadas.
- **Código:** `app/channels/whatsapp.py`, `tests/unit/`.
- **Critério de pronto:** uma mensagem recebida pelo webhook percorre o fluxo da etapa 3, uma assinatura inválida é rejeitada em teste, e os templates estão submetidos.
- **Atenção:** o processo de Business Verification começa nesta etapa, porque depende da fila da Meta (Q-11). No MVP, a política de opt-out do AWS Organizations precisa estar ativa antes do primeiro áudio de paciente enviado ao Amazon Transcribe.

### Etapa 18: deploy na Lightsail

- **Depende de:** etapas 15, 16 e 17.
- **Base:** D-19, D-20 e seção 9.2 da arquitetura.
- **Objetivo:** colocar a aplicação em produção em uma instância única, com rollback testado.
- **Tarefas:**
  - 18.1 Dockerfile e imagem com tag do commit.
  - 18.2 script de deploy por SSH.
  - 18.3 snapshot da instância antes de cada deploy.
  - 18.4 teste de rollback para a tag anterior.
- **Critério de pronto:** a aplicação sobe na Lightsail, e o rollback foi executado e registrado.

---

## Marco E: demo e piloto

### Etapa 19: demo gravada

- **Depende de:** etapa 18.
- **Base:** D-27.
- **Objetivo:** gravar o vídeo que apresenta o produto às clínicas.
- **Tarefas:**
  - 19.1 roteiro com as quatro cenas: agendamento, lembrete T-7 com confirmação, dúvida respondida e resumo diário.
  - 19.2 dados fictícios.
  - 19.3 gravação.
- **Critério de pronto:** o vídeo contém as quatro cenas, sem dado real.

### Etapa 20: pré-piloto

- **Depende de:** etapa 19.
- **Base:** seções 12 e 14 da arquitetura.
- **Objetivo:** cumprir os pré-requisitos legais, técnicos e clínicos antes de qualquer dado real.
- **Tarefas:**
  - 20.1 Business Verification concluída (Q-11).
  - 20.2 templates aprovados pela Meta.
  - 20.3 Embedded Signup assistido.
  - 20.4 forma jurídica definida (Q-14).
  - 20.5 revisão clínica das mensagens fixas (Q-09). A linha OD-02b do [guia de respostas](./guias_respostas/guia_respostas.md) é a primeira a passar por revisão clínica: rosto inchado com febre e dificuldade para engolir recebe hoje a oferta de atendimento, não a mensagem de urgência (decisão 25).
  - 20.6 plano Pro do Supabase e Secrets Manager configurado.
  - 20.7 contrato de tratamento de dados com a lista de subprocessadores.
- **Critério de pronto:** as tarefas 20.1 a 20.7 estão completas, com evidência, e a revisão clínica está registrada.

### Etapa 21: piloto

- **Depende de:** etapa 20 e as metas de Q-15.
- **Base:** Q-15, Q-16 e seção 12 da arquitetura.
- **Objetivo:** operar com a primeira clínica real e medir o resultado.
- **Tarefas:**
  - 21.1 definição das metas, com linha de base.
  - 21.2 entrada da primeira clínica.
  - 21.3 medição das métricas, com o período definido em Q-15.
- **Critério de pronto:** as metas foram definidas antes do início, as métricas estão registradas e a decisão de seguir ou parar está em ADR.

---

## Fora do escopo do MVP

A lista completa do que fica fora do MVP está na seção 10 de [arquitetura.md](./arquitetura.md). Este arquivo não repete essa lista.

## Questões em aberto

As questões Q-xx ficam em [arquitetura.md](./arquitetura.md), seção 13. Cada etapa indica quais questões precisa responder, mas o texto das questões não é copiado aqui.
