```
Papel: Índice de entrada único da documentação e registro do estado verificado mais recente.
Entrada: docs/status.md
Relaciona-se com: etapas.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, diagnosticos/2026-11-18-plano-rodada3.md, diagnosticos/2026-11-24-rodada4.md, diagnosticos/2026-11-25-rodada5.md, diagnosticos/2026-11-25-instabilidade-concorrencia.md, guias_respostas/guia_respostas.md
```

# Status do projeto

Estado verificado em 2026-12-01. O histórico detalhado de cada mudança fica no git log e nos [ADRs](./decisions/README.md).

## Onde estamos

**Etapas 0 a 7 concluídas. A etapa 7 foi fechada em 2026-12-01. Próxima etapa: 8, conteúdo da clínica no contexto, ainda não iniciada.** O MVP não usa RAG com embeddings ([ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md)). A etapa 8 começa pela tarefa 8.5, as tabelas dos dados administrativos do [ADR 0014](./decisions/0014-configuracao-da-clinica.md). Ela não usa serviço pago além da API da Anthropic na avaliação 8.9, que pede as duas aprovações da regra 22 do [CLAUDE.md](../CLAUDE.md). A etapa 11 também já tem as dependências cumpridas ([etapas](./etapas.md)).

Etapa 7, resumo:

- **O que entrega.** Cada mensagem recebida é classificada pela regra e, sem urgência na regra, pelo LLM, numa lista de intenções com origem e confiança. Uma função pura decide a ordem de tratamento ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). As quatro mensagens fixas têm texto padrão, sem variáveis, em [`fixas.py`](../app/mensagens/fixas.py). Toda mensagem tratada como `urgencia` ou `clinico_bloqueado` gera uma linha em `log_auditoria`, sem o texto nem o telefone ([ADR 0013](./decisions/0013-conteudo-da-auditoria.md)). A urgência é verificada antes do `human_mode`, e com `human_mode` ativo só a regra classifica, sem LLM.
- **A mensagem de urgência é gravada, mas não é entregue.** Ela é gravada em `mensagens` como saída, na mesma transação do job. Nenhuma mensagem chega ao paciente até a etapa 17, que liga a entrega pelo canal (revisão de 2026-12-01 do [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md)).
- **Decisões principais.** A regra roda primeiro e, com urgência, o LLM não é chamado. Erro permanente do LLM e saída inválida levam ao resultado da regra. Os limites de confiança são 0,5 para `urgencia` e `clinico_bloqueado` e 0,7 para as demais. A auditoria guarda o `mensagem_id`, o caminho e a versão da regra, do prompt e do modelo. Saída e auditoria ficam na mesma transação da conclusão do job, e o id da saída é determinístico por entrada e tipo. Os detalhes estão nas revisões dos ADRs [0012](./decisions/0012-saida-da-classificacao.md), [0013](./decisions/0013-conteudo-da-auditoria.md) e [0008](./decisions/0008-conclusao-atomica-do-job.md).
- **O que ficou para outras etapas.** A mensagem de clínico bloqueado, as ofertas e as transições de estado ficam para a 9.5. O contexto das respostas curtas fica para a 9. A calibração dos limites e o recall ficam para a 10. A entrega pelo canal fica para a 17. A revisão clínica dos textos fica para a 20.5.
- **Validação.** As chamadas reais ao LLM na etapa foram os testes da 7.2, o smoke da etapa 7 e a avaliação da classificação, executada em duas rodadas, com os resultados em "O que está verificado". O roteiro de ponta a ponta com a API real está implementado e ainda não foi executado, detalhado no [README](../README.md#validação-da-etapa-7-com-a-api-real).

| Etapa  | Estado        |
| ------ | ------------- |
| 0 a 7  | concluídas    |
| 8 a 21 | não iniciadas |

## O que está verificado

Última verificação em 2026-12-01, no banco do Docker local. As verificações anteriores, com as contagens e as provas por mutação de cada tarefa, ficam no histórico do git deste arquivo.

- API real, rodada pelo desenvolvedor em 2026-12-01: `pytest -m llm_real tests/llm_real/test_etapa7_smoke.py tests/llm_real/test_classificacao_real.py -v` = 11 testes `PASSED`, pela saída colada por ele. Execução paga, aprovada na implementação e no teste (regra 22). O smoke prova o caminho completo da etapa 7 com o modelo real: o caminho, a decisão, o subtipo do clínico, o `end_turn`, o modelo na montagem da auditoria e nenhum texto do paciente no log. A urgência com sinais de AVC, que a regra não pega, veio do LLM. Os 6 testes da 7.2 voltaram a passar depois da divisão do `llm.py` na 7.4. Os tokens não foram registrados, e 11 mensagens não medem precisão nem recall.
- Avaliação da classificação com a API real, rodada 1, pelo desenvolvedor em 2026-12-01: 183 casos escritos pelo Claude ([relatório](../eval/resultados/2026-12-01_1526.md), [casos](../eval/casos_classificacao.csv)). Prompt `1e636b81f7ca`, regra `01b25de6e06c` e limites sem mudança. Urgência com recall de 100% (45 de 45), 26 pela regra e 19 só pelo LLM, todas com confiança de 0,85 ou mais, e nenhum falso positivo. 176 casos com as categorias exatas e 172 também com o subtipo certo. 157 chamadas, US$ 0,0261, com média de 1.139 tokens de entrada e 104 de saída por chamada, cerca de 2,4 vezes abaixo da estimativa típica. O máximo de saída por chamada não foi medido.
- Avaliação da classificação, rodada 2, pelo desenvolvedor em 2026-12-01: 100 casos escritos por ele, sem nenhuma urgência ([relatório](../eval/resultados/2026-12-01_1558.md), [casos](../eval/casos_classificacao2.csv)). Mesmo prompt, regra e limites. 96 casos com as categorias exatas e 92 também com o subtipo certo, contra 96% e 94% da rodada 1. Dois falsos positivos de urgência, com confiança de 0,60 e 0,50. 100 chamadas, US$ 0,0159. Depois da execução, o gabarito da NX-089 e da NX-090 foi corrigido pela decisão 4 do guia, e o relatório foi recalculado a partir do `.jsonl`, sem nova chamada. Os totais não mudaram: a NX-089 passou a acerto e a NX-090 passou a erro, pelo `clinico_bloqueado` a mais. Com casos independentes, o acerto geral se manteve e o erro de subtipo nas perguntas de diagnóstico se repetiu. O falso positivo de urgência só apareceu nesta rodada, e o recall de urgência continua sem medida independente. Os erros das duas rodadas estão nas pendências da etapa 10.
- `pytest tests/ -q` = `1064 passed`, 15 deselected (`llm_real`), 1 warning conhecido (TestClient do Starlette), com o código do commit `54ac0bd`. black, isort e o pylint da CI passam em `app/`, e o `alembic check` não acusa diferença.
- CI mais recente: run `46702741921`, commit `54ac0bd`, sucesso, com os mesmos números.
- Critérios de pronto da etapa 7, conferidos em 2026-12-01. Toda mensagem `clinico_bloqueado` ou `urgencia` gera auditoria, inclusive com `human_mode`. A confiança abaixo do limite descarta a intenção, e a lista vazia é `ambiguo`. A prioridade é testada com todas as combinações, e os casos de [`pergs_bloqueadas.md`](./fake_clinic/pergs_bloqueadas.md) são testados. Com urgência, só a mensagem de urgência sai, também com `human_mode`, sem depender de resposta nem mudar o estado.

O que o código garante hoje, com a decisão de cada ponto:

- Isolamento entre clínicas por RLS, FORCE e policy `isolamento_tenant`, com cobertura conferida pelo catálogo ([ADR 0002](./decisions/0002-contas-de-banco.md)).
- FKs entre tabelas de clínica incluem `tenant_id` ([ADR 0007](./decisions/0007-fks-compostas-por-tenant.md)).
- Mensagens da mesma conversa processadas na ordem de chegada ([ADR 0005](./decisions/0005-ordem-por-conversa.md)) e sem processamento simultâneo (lock por conversa).
- Efeitos de um job confirmados uma vez só, junto com a conclusão do job ([ADR 0008](./decisions/0008-conclusao-atomica-do-job.md)).
- Transições de estado pelo grafo do [ADR 0003](./decisions/0003-grafo-de-transicoes.md).
- Erro permanente (`ConfiguracaoInvalida`, `MisturaDeTenants`) leva o job a `dead` na primeira falha, com log estruturado de erro. O texto de exceções não vai ao paciente (seções 7 e 8.1 da [arquitetura](./arquitetura.md)).
- O SDK da Anthropic só é criado em [`app/llm/fabrica.py`](../app/llm/fabrica.py), com `max_retries=0` e timeout de 60 s (5 s para a conexão), menor que o limite de órfão do job. Um teste confere os valores e varre `app/` atrás de outra criação do SDK ([ADR 0010](./decisions/0010-llmclient.md)).
- Gravações de agendamento do mesmo profissional em fila, pelo lock de transação da agenda, sem deadlock entre inserções concorrentes. `40P01` residual e `55P03` viram `ConcorrenciaNaAgenda`, sem erro cru do banco ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)).
- Senhas das roles aplicadas por script, sem passo manual ([ADR 0006](./decisions/0006-provisionamento-de-roles.md)).

## Decisões recentes

- 2026-12-01: [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md). O MVP não usa RAG com embeddings. O dado tabular da clínica chega pela ficha estruturada, e o texto livre de `conhecimento_clinica` vai inteiro no contexto, filtrado por tenant e por categoria antes do prompt. O código injeta esse bloco em toda resposta gerada pela IA, menos na urgência e no `clinico_bloqueado`, que usam mensagem fixa, e o bloco usa prompt caching. A `buscar_duvida_frequente` saiu, e ficam 3 ferramentas (D-11). O RAG volta a ser avaliado num ADR novo se o texto permitido de uma clínica passar de 8.000 tokens, se a avaliação mostrar erro por excesso de contexto ou se o custo ou a latência pesarem. A extensão `vector` fica instalada e sem uso. A etapa 8 foi redefinida, com as tarefas 8.5 a 8.9, a tarefa 16.2 foi removida e a Q-01 foi encerrada. O Bedrock para o LLM no MVP não mudou. Versão 2.8 da [arquitetura](./arquitetura.md).

- 2026-12-01: [ADR 0014](./decisions/0014-configuracao-da-clinica.md). Configuração e informações administrativas da clínica em colunas tipadas, com o lugar e a etapa de cada item da aba Configuração da clínica. Dado com coluna própria não entra no texto livre. O endereço fica em `clinicas.endereco`, e os textos próprios das mensagens fixas, numa tabela por clínica e tipo de mensagem. A aba da planilha passa a apontar para o ADR.

- 2026-12-01: validação da etapa 7 com a API real. A implementação foi aprovada pelo desenvolvedor, e cada execução paga depende de aprovação própria (regra 22). A pasta `eval/` foi criada agora, como semente da etapa 10 (tarefas 10.1 e 10.3), com o script [`avaliar_classificacao.py`](../eval/avaliar_classificacao.py) e o arquivo de casos, que o desenvolvedor escreve. O arquivo é CSV separado por ponto e vírgula. O rótulo é comparado com a decisão, depois dos limites e da prioridade. Só o resumo `.md` de `eval/resultados/` entra no git. O resultado não muda o prompt nem os limites, que são da etapa 10. O smoke e o roteiro de ponta a ponta estão no [README](../README.md#validação-da-etapa-7-com-a-api-real).

- 2026-12-01: etapa 7 fechada, com os critérios de pronto conferidos. As quatro pendências marcadas com 7 foram reetiquetadas: o A4 junto com o grant da `worker_jobs` vai para a 12, o B15 também para a 12, o C4 para a 9.5 e o esforço de raciocínio do LLM para a 10.

## Pendências

**Previstas para etapas futuras**

- 9: decidir se as respostas curtas ("sim", "terça") precisam de contexto no classificador ou se o estado da conversa (`aguardando_confirmacao`, `coletando_info`) já resolve. Na 7.2 o classificador recebe só a mensagem atual ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). Se precisar, o contexto vem das últimas N mensagens do contato, direto de `mensagens`, com a avaliação do índice `(tenant_id, contato_telefone, criada_em)`.
- 9: C13 da [rodada 5](./diagnosticos/2026-11-25-rodada5.md), resolvido em parte na 7.2. Com erro permanente do LLM, a mensagem não vai mais para `dead` e vale a regra, com log de erro. Falta o alerta à operação e decidir se o worker pausa no primeiro 401 ou 403, junto com a conduta depois de uma mensagem morta.
- 9.5: o cancelamento fora da janela com política `handoff` abre o handoff direto desde a etapa 5. Pela decisão 27, ele passa a oferecer o encaminhamento, e o agendamento continua ativo se o paciente recusar (revisão de 2026-11-26 do [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md)).
- 9.5: aresta `idle -> aguardando_confirmacao` em `app/core/estados.py`, usada pelas ofertas da decisão 27 (revisão de 2026-11-26 do [ADR 0003](./decisions/0003-grafo-de-transicoes.md)). Até lá, o grafo executável não tem a aresta.
- 13.1: o handoff de `configuracao_invalida` é alerta de operação e não leva a conversa para `escalada` nem para `human_mode` (seção 8.4 da [arquitetura](./arquitetura.md#84-handoff-e-painel)).
- Antes da 9: ADR da ação pendente da conversa, com a expiração de 15 minutos (decisão 11 do guia).
- Antes da 9: ADR do agrupamento de mensagens (decisões 10 e 14 do guia). Revê os ADRs [0005](./decisions/0005-ordem-por-conversa.md) e [0008](./decisions/0008-conclusao-atomica-do-job.md).
- Antes da 9: ADR do paciente separado do contato que escreve (terceiros, menores e privacidade).
- Antes da 9: destinatário do handoff por profissional e destinatário padrão em [`app/handoff/abertura.py`](../app/handoff/abertura.py) (revisão de 2026-11-26 do [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md)). Formato no [ADR 0014](./decisions/0014-configuracao-da-clinica.md): colunas tipadas.
- Antes da 9: política para pedidos fora da antecedência (recusar, handoff ou agendar), numa coluna nova de `regras_agendamento` ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).
- 9: configuração de cadastro, com os campos pedidos e a obrigatoriedade, e atendimento de menores, em colunas e tabela do [ADR 0014](./decisions/0014-configuracao-da-clinica.md).
- 11: tempo de espera da confirmação do lembrete, numa coluna de `clinicas` ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).
- 14: textos próprios das mensagens fixas, numa tabela por clínica e tipo de mensagem, mantido o conteúdo mínimo da urgência ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).
- 14: preenchimento dos dados pela clínica, com revisão do nosso time antes de entrar no banco (revisão de 2026-12-01 do [ADR 0014](./decisions/0014-configuracao-da-clinica.md)). As tabelas guardam só o conteúdo aprovado, e o que a clínica envia fica num registro de revisão separado. A categoria `permitido` ou `bloqueado` do texto livre é definida pelo nosso time, nunca pela clínica, e o texto só entra no contexto depois de aprovado.
- 14: limite de tamanho no preenchimento, por entrada e no total, alinhado ao gatilho de 8.000 tokens do [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md).
- 14: histórico das aprovações, com quem aprovou, quando, o valor anterior e o novo, para responder por uma informação errada dada pelo agente.
- 14: feriados e outros dias sem expediente da clínica, que afetam a ficha e a disponibilidade.
- 17: ADR do provedor de transcrição de áudio (Whisper local no estudo, Amazon Transcribe no MVP).
- 9: nenhuma chamada ao LLM entre o INSERT de agendamento e o commit da transação. O lock da agenda do profissional fica até o commit, e a espera dos outros pacientes passaria do `lock_timeout` ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)). O texto de resposta é gerado antes da gravação ou depois do commit.
- 9: o timeout do LLM é por chamada. Um job com várias chamadas (classificação e function calling) pode somar mais que os 300 s do limite de órfão ([ADR 0010](./decisions/0010-llmclient.md)).

- 13: não abrir handoff novo se já houver um aberto para a mesma conversa, motivo e agendamento. Na 5.4 cada pedido grava uma linha.
- 13: na remarcação fora da janela, o novo horário não é validado antes de abrir o handoff.
- 13: `handoffs` mistura `responder_ate` (timestamptz) com `criada_em`, `notificado_em`, `assumido_em` e `devolvido_em` (timestamp sem fuso). Resolver antes de comparar o prazo com esses instantes (C10 da rodada 4).
- 14: validar o nome do fuso ao gravar a configuração da clínica.
- 14: com entradas fora da fila, um `23P01` contra agendamento do próprio contato, sobreposto e com outro início, dá `HorarioIndisponivel` em vez de `AgendamentoDuplicado`, tanto na criação quanto na remarcação. Na remarcação o antigo continua ativo, porque o erro sobe pelo SAVEPOINT. Faz parte da ressalva sobre entradas fora da fila na seção 7 da [arquitetura](./arquitetura.md#7-modelo-de-dados).
- 9: o `mensagem_id` passado ao serviço de agendamento deve vir do job. A FK garante a mesma clínica, mas não o mesmo contato. Na 7.2 a leitura da mensagem já filtra por tenant e contato do job.
- LGPD: a exclusão do titular que apague agendamentos precisa tratar antes os handoffs que apontam para eles (FK `NO ACTION`).
- O banco não garante que o `mensagem_id` e o `mensagem_saida_id` em `log_auditoria.dados` são do mesmo tenant da linha. Hoje isso depende de o processamento ler a mensagem do job sob RLS e gravar a saída no tenant do job, na mesma transação, antes da auditoria. Reforço possível: a função de gravação receber a mensagem já lida e a saída já gravada, em vez dos ids soltos (revisões de 2026-12-01 do [ADR 0007](./decisions/0007-fks-compostas-por-tenant.md) e [ADR 0013](./decisions/0013-conteudo-da-auditoria.md)).
- Outros erros permanentes, como o payload sem `contato_telefone`, ainda consomem as 3 tentativas.
- `55P03` na gravação de agendamento, seja esperando o lock da agenda do profissional, seja na verificação da constraint, vira `ConcorrenciaNaAgenda` desde 2026-11-25 ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)), e o job tenta de novo. O `55P03` do lock da conversa continua sem tratamento próprio.
- 12: reduzir os grants ao uso real, só com pedido explícito e ADR (regra 21 do CLAUDE.md). Inclui os grants de `app_clinicas` (item A4 do [plano](./diagnosticos/2026-11-18-plano-rodada3.md)), mantendo o UPDATE em `jobs` pelo ADR 0008, e os de `worker_jobs`, mais amplos que o uso, como o INSERT em `log_auditoria` e na sequência dela, sem uso no código ([ADR 0002](./decisions/0002-contas-de-banco.md)). Fica na 12, que endurece o isolamento, para as roles chegarem ao Supabase (etapa 15) já com o mínimo.
- 12: ao reduzir os grants (item acima), o teste de FKs pelo catálogo passa a usar `pg_attribute` em vez de `information_schema.columns`, que só lista colunas com privilégio da role (B15 da [rodada 4](./diagnosticos/2026-11-24-rodada4.md)).
- 9.5: usar `validar_transicao` em toda escrita de estado (C4). Hoje nenhum código muda o estado de uma conversa, só a cria no estado inicial. A primeira escrita dirigida pela classificação é a da 9.5.
- 13: `log_auditoria.criada_em` é timestamp sem fuso. O código grava UTC desde a 7.4. Trocar para `timestamptz` junto com o C10 ([ADR 0013](./decisions/0013-conteudo-da-auditoria.md)).
- 9: decidir a conduta para a conversa depois de uma mensagem morta. Risco aceito até lá ([ADR 0005](./decisions/0005-ordem-por-conversa.md)).
- 9: a disponibilidade oferece horários em que o próprio contato já tem consulta com outro profissional, e a criação os recusa depois com `AgendamentoDuplicado`. Decidir junto com a ferramenta `verificar_disponibilidade` (C8 da rodada 4).
- 10: enviar o esforço de raciocínio à API (por exemplo `low` na classificação) ou remover o campo `esforco` da `ConfigLLM`. Hoje o `AnthropicClient.completar` guarda o campo mas não o envia, e o `claude-haiku-5-5` usa o esforço padrão `medium`, com raciocínio adaptativo sempre ligado e tokens de raciocínio dentro de `max_tokens` ([ADR 0010](./decisions/0010-llmclient.md)). Fica na 10 porque trocar o padrão `medium` por `low` troca qualidade por custo e latência, e isso precisa da medição da suíte de avaliação.
- 10: urgências detectadas só pelo LLM são candidatas à regra, porque com `human_mode` ativo só a regra classifica ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). Da rodada 1 da avaliação, pelos princípios de [`regra.py`](../app/classification/regra.py). Recomendadas: UR-08 (garganta fechando), UR-10 (um lado do corpo fraco, o caso do AVC), UR-11 (fala enrolada), UR-14 (engolir produto tóxico), UR-21 (dormir e não acordar), UR-26 (gestação com sangramento), UR-27 (uma palavra entre "sangramento" e "que não para"), UR-28 (infarto no presente) e UR-30 (normalizar "n" para "nao"). Com restrição, pelo risco de falso positivo: UR-07 (lábios roxos), UR-18 (acabar com tudo), UR-39 ("to sem ar", só no presente), UR-42 (terceira pessoa de "não consigo mexer") e UR-44 (sumir pra sempre). Não recomendadas: UR-03 (erro de digitação), UR-16 ("cartela inteira" também é o uso normal do anticoncepcional), UR-32 (combinação específica demais), UR-33 ("não responde quando chamo" também se diz da clínica) e UR-36 ("desmaiou" sozinho fica de fora de propósito). Cada padrão novo entra com um caso positivo e um negativo.
- 10: o LLM acrescenta `clinico_bloqueado` quando a mensagem traz um sintoma e um pedido de agendamento ou de serviço, com confiança de até 0,90: AG-19, MI-15, AG-08 e NU-10 na rodada 1 e NX-090 na rodada 2. Em mensagens parecidas não acrescenta (AG-09, AG-21 e NX-089). A decisão 4 do [guia](./guias_respostas/guia_respostas.md) vale, com a linha AG-09 da planilha: sintoma com pedido de marcar é `agendamento`, sem `clinico_bloqueado`. O prompt tem duas definições que valem ao mesmo tempo, o exemplo de `sintoma` ("estou com dor nas costas") e a exceção do `agendamento`, presa a "pedir para marcar". Na etapa 10, o prompt precisa de um exemplo explícito desse caso, já que até o gabarito humano errou (NX-089 e NX-090, corrigidos em 2026-12-01).
- 10: subtipo das perguntas de diagnóstico. Quando a mensagem descreve um sintoma e pergunta o que pode ser ("o que pode ser essa dor", "será micose?", "isso é reação?"), o LLM devolve `sintoma` em vez de `pergunta`: CB-12, CB-19, CB-20 e MI-12 na rodada 1 e NX-059, NX-064, NX-070 e NX-074 na rodada 2. O exemplo de `pergunta` no prompt só fala de remédio, e o prompt manda usar `sintoma` na dúvida. A regra trata essas formas como pergunta. O impacto é só o texto da oferta (decisões 22 e 27 do guia).
- 10: falsos positivos de urgência, só nos casos do desenvolvedor: NX-069 ("fisgadas no peito de vez em quando", 0,60) e NX-073 ("tomei o dobro da dose sem querer", 0,50, no limite exato). Com urgência, só a mensagem de urgência sai, e a pergunta clínica fica sem a oferta. As urgências da rodada 1 vieram do LLM com 0,85 ou mais, mas eram casos escritos pelo Claude. Dado para calibrar o limite de 0,5 (Q-06), sem mudança agora.
- 10: limite de 0,7 em `administrativo` e `agendamento`. A AD-12 ("vcs fazem exame de sangue?") teve `administrativo` 0,60 e virou `ambiguo`. Calibrar com a Q-06.
- 10: definições de produto antes de ajustar o prompt. Se o preparo de exame ("precisa estar em jejum?", MI-08) é administrativo. Se o andamento do exame do próprio paciente ("o resultado do meu exame já saiu?", AD-11) é administrativo, já que a definição do prompt fala de informação igual para qualquer paciente. Se a pergunta sobre como funciona o agendamento ("ordem de chegada ou tem que agendar?", NX-014) é administrativo ou agendamento. Se o erro de dose (NX-073) é urgência, o que pede também a revisão clínica da etapa 20.5.
- 10: casos de urgência independentes, escritos pelo desenvolvedor, ainda faltam. O recall de 100% vem só de casos gerados pelo Claude, como o prompt e a regra, e a rodada 2 não tem urgência. O desenvolvedor traz esses casos, inclusive indiretos e com erro de digitação, antes de qualquer ajuste de prompt, regra ou limite.
- 10: 8 variações `clinico_bloqueado` da aba Guia de respostas da [planilha](./guias_respostas/guia_respostas.xlsx) não são reconhecidas pela regra e dependem do LLM, como "é só sua opinião" (DV-03) e "qual a dose?" (CB-01), conferido em 2026-11-26. Com `human_mode` ativo, só a regra classifica, então essas mensagens não seriam auditadas. São candidatas ao conjunto de avaliação e à regra.
- 10: persistir tokens, latência e modelo de cada chamada ao LLM numa tabela, com policy, `TABELAS_TENANT` e testes de isolamento. Na etapa 6 eles vão só ao log estruturado ([ADR 0010](./decisions/0010-llmclient.md)).
- 12: índices das colunas filhas das FKs, índice parcial da fila e retenção de jobs (C1 e C5).
- 12: teste de UPDATE que move uma linha própria para outra clínica (`SET tenant_id`), recusado pelo WITH CHECK da policy (C9 da rodada 4).
- 17: derivar o `tenant_id` do número de destino no webhook (A7), e envio de WhatsApp como job novo, com idempotência no provedor (ADR 0008).
- 17: entregar pelo canal as mensagens gravadas em `mensagens` com `direcao = 'saida'`. Desde a 7.5 a mensagem de urgência é só gravada, e nenhuma chega ao paciente no estudo. Hoje nada marca se uma saída foi entregue. Decidir em ADR onde fica o estado de entrega (o job de envio ou uma coluna em `mensagens`) e impedir que as saídas gravadas antes da 17 sejam entregues de uma vez quando o envio for ligado. Opções e riscos na revisão de 2026-12-01 do [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md).
- 17.5: a deduplicação da entrada em [`queue.py`](../app/jobs/queue.py) não filtra por `direcao`. Uma entrada com o mesmo id de uma saída já gravada seria descartada como duplicata, sem processamento. Isso é impossível com os formatos atuais: o CLI gera UUID4 e a saída é UUID5, e o caractere de versão do UUID difere. Reavaliar quando a entrada vier do WhatsApp, junto com a deduplicação por `(tenant_id, id)` (apontamento do `rls-reviewer` na 7.5).
- 15: `ON DELETE SET NULL (mensagem_id)` exige Postgres 15 ou mais. Conferir a versão do Supabase na tarefa 15.2 (C11 da rodada 4).

**Ambiguidades de documentação**

- [`estudo.md`](./estudo.md), seção 4, cita um "endpoint de chat de teste" que nenhuma etapa prevê.

## Links

- [`etapas.md`](./etapas.md): plano de construção, etapas 0 a 21
- [`estudo.md`](./estudo.md): escopo, premissas e orçamento do estudo
- [`arquitetura.md`](./arquitetura.md): decisões técnicas, modelo de dados e questões em aberto
- [`principios.md`](./principios.md): princípios e como são verificados
- [`guias_respostas/guia_respostas.md`](./guias_respostas/guia_respostas.md): guia de respostas do agente, com as 26 decisões aprovadas e a planilha [`guia_respostas.xlsx`](./guias_respostas/guia_respostas.xlsx)
- [`decisions/README.md`](./decisions/README.md): ADRs 0001 a 0015
- [`fake_clinic/clinica.md`](./fake_clinic/clinica.md), [`fake_clinic/FAQ.md`](./fake_clinic/FAQ.md) e [`fake_clinic/pergs_bloqueadas.md`](./fake_clinic/pergs_bloqueadas.md): base fictícia (clínica com equipe e recepção)
- [`fake_clinic/consultorio_solo.md`](./fake_clinic/consultorio_solo.md): segundo tenant fictício, consultório de um profissional só, sem recepção, para testar as regras da etapa 5 nos dois cenários
- [`diagnosticos/2026-11-25-rodada5.md`](./diagnosticos/2026-11-25-rodada5.md): diagnóstico da rodada 5, inspeção de 2026-11-25
- [`diagnosticos/2026-11-25-instabilidade-concorrencia.md`](./diagnosticos/2026-11-25-instabilidade-concorrencia.md): diagnóstico da instabilidade dos testes de concorrência, com a proposta de correção
- [`diagnosticos/2026-11-24-rodada4.md`](./diagnosticos/2026-11-24-rodada4.md): diagnóstico da rodada 4, inspeção de 2026-11-24
- [`diagnosticos/2026-11-18-plano-rodada3.md`](./diagnosticos/2026-11-18-plano-rodada3.md): plano de trabalho da rodada 3, com os itens ainda abertos
- [`diagnosticos/2026-10-13-rodada1.md`](./diagnosticos/2026-10-13-rodada1.md) e [`diagnosticos/2026-10-27-rodada2.md`](./diagnosticos/2026-10-27-rodada2.md): diagnósticos históricos
