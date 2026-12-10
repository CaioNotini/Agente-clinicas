```
Papel: Lista única das pendências do projeto, agrupadas pela etapa em que devem ser resolvidas.
Entrada: docs/status.md
Relaciona-se com: status.md, etapas.md, decisions/README.md, arquitetura.md, guias_respostas/guia_respostas.md
```

# Pendências

Este arquivo é o dono das pendências. Os outros documentos citam o ID P-NNN e não repetem o texto.

- Uma pendência resolvida não é apagada. Ela sai da sua etapa e vira uma linha na seção [Resolvidas](#resolvidas), com ID, data, resumo curto e link para o commit ou o ADR que resolveu.
- Um ID nunca é reaproveitado.
- "Origem" diz onde o item aparecia quando entrou aqui. "seção Pendências do status.md" se refere ao `status.md` até o commit `6c87317`.

## Antes da etapa 9

### P-001

ADR da ação pendente da conversa, com a expiração de 15 minutos (decisão 11 do guia).

Decidido em 2026-12-08: a ação pendente fica em colunas tipadas de `conversas` com IDs (tipo, profissional_id, servico_id, inicio, agendamento_id, expira_em), com FKs compostas ([ADR 0007](./decisions/0007-fks-compostas-por-tenant.md)) e CHECK coerente com o tipo. Expira em 15 min. O {resumo_da_acao} é montado pelo código. Na confirmação o código reconfere a disponibilidade, e se o horário estiver ocupado na espera, oferece os próximos horários. O ADR registra o princípio da etapa: o modelo não grava nada, as ferramentas de escrita (propor_agendamento, propor_cancelamento, propor_remarcacao) são propostas, o código valida, grava a ação pendente e responde com texto próprio, e a execução (servico.criar, servico.cancelar, servico.remarcar) acontece só no turno da confirmação feita pelo código, sem chamada ao LLM nesse turno, para não chamar o LLM entre o INSERT e o commit ([ADR 0008](./decisions/0008-conclusao-atomica-do-job.md), [ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)). As ferramentas permitidas por estado ficam no registry, e chamada fora da lista do estado é rejeitada pelo código.

Origem: seção Pendências do status.md, [guia de respostas](./guias_respostas/guia_respostas.md), seção 8.1 da [arquitetura](./arquitetura/fluxo-mensagem.md#81-mensagem-recebida), etapa 9 de [etapas.md](./etapas.md).

### P-002

ADR do agrupamento de mensagens (decisões 10 e 14 do guia). Revê os ADRs [0005](./decisions/0005-ordem-por-conversa.md) e [0008](./decisions/0008-conclusao-atomica-do-job.md).

Decidido em 2026-12-08: com um job pending ainda não capturado do contato, a nova mensagem não cria job e empurra o run_at para least(primeira + 12 s, now() + 4 s), e o job processa o lote. Com o job em processing, cria job novo. A regra de urgência no enfileiramento usa run_at = now(). O ADR trata a corrida pending/processing e revê os [ADR 0005](./decisions/0005-ordem-por-conversa.md) e [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md).

Origem: seção Pendências do status.md, [guia de respostas](./guias_respostas/guia_respostas.md), seção 8.1 da [arquitetura](./arquitetura/fluxo-mensagem.md#81-mensagem-recebida), etapa 9 de [etapas.md](./etapas.md), [ADR 0012](./decisions/0012-saida-da-classificacao.md) (Relação com outras decisões).

### P-003

ADR do paciente separado do contato que escreve (terceiros, menores e privacidade).

Decidido em 2026-12-08: o contato é tratado como possível responsável. O agendamento guarda `paciente_nome`, `paciente_nascimento` quando coletado e `paciente_convenio` com o nome resolvido no cadastro do tenant quando coletado. O ADR 0018 registra a consequência de LGPD.

Origem: seção Pendências do status.md, [guia de respostas](./guias_respostas/guia_respostas.md).

### P-004

Destinatário do handoff por profissional e destinatário padrão em [`app/handoff/abertura.py`](../app/handoff/abertura.py) (revisão de 2026-11-26 do [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md)). Formato no [ADR 0014](./decisions/0014-configuracao-da-clinica.md): colunas tipadas.

Decidido em 2026-12-09: acrescentar apenas `profissionais.telefone_handoff`, que aceita nulo. Quando houver telefone do profissional, usar esse destino e mostrar o nome dele em `{destino}`. Caso contrário, usar `clinicas.telefone_plantao` e mostrar “a equipe da clínica”. O telefone fica fora da mensagem ao paciente. P-004 aberta.

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisões de 2026-11-26 e 2026-12-01), [ADR 0014](./decisions/0014-configuracao-da-clinica.md), [guia de respostas](./guias_respostas/guia_respostas.md).

### P-005

Política para pedidos fora da antecedência (recusar, handoff ou agendar), numa coluna nova de `regras_agendamento` ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).

Decidido em 2026-12-08: coluna regras_agendamento.politica_fora_antecedencia com os valores recusar, handoff e agendar.

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md), [guia de respostas](./guias_respostas/guia_respostas.md).

## Etapa 9

### P-006

Decidir se as respostas curtas ("sim", "terça") precisam de contexto no classificador ou se o estado da conversa (`aguardando_confirmacao`, `coletando_info`) já resolve. Na 7.2 o classificador recebe só a mensagem atual ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). Se precisar, o contexto vem das últimas N mensagens do contato, direto de `mensagens`, com a avaliação do índice `(tenant_id, contato_telefone, criada_em)`.

Decidido em 2026-12-08: parser determinístico de confirmação ("1", "2", "sim", "não" e variações) no estado aguardando_confirmacao, antes do LLM. A regra de urgência vem antes de tudo. O classificador continua recebendo só a mensagem atual.

Origem: seção Pendências do status.md, [ADR 0012](./decisions/0012-saida-da-classificacao.md) (revisão de 2026-11-26, tarefa 7.2).

### P-007

C13 da [rodada 5](./arquivo/diagnosticos/2026-11-25-rodada5.md), resolvido em parte na 7.2. Com erro permanente do LLM, a mensagem não vai mais para `dead` e vale a regra, com log de erro. Falta o alerta à operação e decidir se o worker pausa no primeiro 401 ou 403, junto com a conduta depois de uma mensagem morta.

Decidir a conduta para a conversa depois de uma mensagem morta. Risco aceito até lá ([ADR 0005](./decisions/0005-ordem-por-conversa.md)).

Decidido em 2026-12-08: o consumo pausa no primeiro 401 ou 403, inclusive para os lembretes da etapa 11. Risco: a pausa geral pode deixar uma urgência sem a resposta fixa. Direção aprovada em 2026-12-09: a pausa preserva o caminho de urgência detectada pela regra. A implementação desta exceção segue aberta. O alerta é um evento de log dedicado. Mensagem morta por outro erro permanente gera mensagem fixa de indisponibilidade ao paciente mais alerta, sem handoff automático (exceção da decisão 27). O estado e a ação pendente são mantidos, e a ação expira sozinha.

Origem: seção Pendências do status.md (dois itens, fundidos aqui), C13 da [rodada 5](./arquivo/diagnosticos/2026-11-25-rodada5.md), [ADR 0005](./decisions/0005-ordem-por-conversa.md) (Consequências), [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-24), [ADR 0010](./decisions/0010-llmclient.md) (revisão de 2026-11-26).

### P-008

Configuração de cadastro, com os campos pedidos e a obrigatoriedade, e atendimento de menores, em colunas e tabela do [ADR 0014](./decisions/0014-configuracao-da-clinica.md).

Decisão atualizada em 2026-12-09. A tabela `campos_cadastro` registra `tenant_id`, `nome_campo`, `obrigatorio` e `ordem`. A ferramenta `registrar_dados_paciente` aceita nome, nascimento e convênio ([P-072](./pendencias.md#p-072)). O nome fica fora da tabela. Zero linhas bloqueiam a proposta e qualquer linha configura o cadastro. P1 e solo usam nascimento na ordem 1 e convênio na ordem 2. Os campos configuráveis são `data_nascimento` e `convenio`. Cada linha indica um campo pedido. Com `obrigatorio = false`, o agente pergunta e aceita a omissão. Testar que `propor_agendamento` segue normalmente quando falta somente um campo opcional. O código sempre exige o nome, conforme o [ADR 0018](./decisions/0018-paciente-do-agendamento.md). A coluna `clinicas.atende_menores` registra a política de atendimento a menores.

Critério de teste para `propor_agendamento`: com zero linhas do tenant, mesmo que a chamada traga todos os dados do paciente, o código bloqueia a ação pendente de agendamento, registra o evento operacional “cadastro não configurado” com o `tenant_id` autorizado e cria uma oferta confirmável de handoff com mensagem fixa. A migration cria o schema sem inserir dados de tenant. O carregador idempotente configura P1 e a fixture da etapa 5 configura o solo. A P-008 segue aberta até a integração ao fluxo de coleta.

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md), [guia de respostas](./guias_respostas/guia_respostas.md).

### P-009

Nenhuma chamada ao LLM entre o INSERT de agendamento e o commit da transação. O lock da agenda do profissional fica até o commit, e a espera dos outros pacientes passaria do `lock_timeout` ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)). O texto de resposta é gerado antes da gravação ou depois do commit.

Decidido em 2026-12-08: resolvida por construção pelo princípio registrado na [P-001](#p-001). Garantida por teste com espião em _travar_agenda.

Origem: seção Pendências do status.md, [ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md) (Restrições).

### P-010

O timeout do LLM é por chamada. Um job com várias chamadas (classificação e function calling) pode somar mais que os 300 s do limite de órfão ([ADR 0010](./decisions/0010-llmclient.md)).

Decidido em 2026-12-08: teto de 3 rodadas de ferramenta e prazo total de 200 s por job, medido por relógio monotônico e conferido antes de cada chamada. Se estourar, o job tem falha transitória.

Origem: seção Pendências do status.md, [ADR 0010](./decisions/0010-llmclient.md) (Timeout e nova tentativa do SDK).

### P-011

O `mensagem_id` passado ao serviço de agendamento deve vir do job. A FK garante a mesma clínica, mas não o mesmo contato. Na 7.2 a leitura da mensagem já filtra por tenant e contato do job.

Decidido em 2026-12-08: resolvida por construção pelo princípio registrado na [P-001](#p-001).

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-24, que ainda cita a etapa 7).

### P-012

A disponibilidade oferece horários em que o próprio contato já tem consulta com outro profissional, e a criação os recusa depois com `AgendamentoDuplicado`. Decidir junto com a ferramenta `verificar_disponibilidade` (C8 da rodada 4).

Decidido em 2026-12-08: a ferramenta verificar_disponibilidade filtra os horários em que o próprio contato já tem consulta, usando listar_ativos com contato_telefone. A AgendaPropria não muda.

Origem: seção Pendências do status.md, C8 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md).

### P-013

Se as intenções seguintes ao `clinico_bloqueado` saem na mesma resposta ou no turno seguinte fica para a etapa 9.

Decidido em 2026-12-08: com uma oferta aberta, as intenções seguintes ficam para o turno seguinte.

Origem: [ADR 0012](./decisions/0012-saida-da-classificacao.md) (Regra de prioridade).

### P-064

Casos do meio do agendamento da avaliação 8.9, fora de `eval/casos_respostas.csv` porque conferem o estado da conversa, que só existe na etapa 9. Definidos pelo desenvolvedor em 2026-12-02:

| id | estado | mensagem | esperado |
| --- | --- | --- | --- |
| ag-01 | coletando_info, pediu a data de nascimento | antes disso, vcs aceitam amil? | diz que não atende Amil e lista os convênios da base, sem citar particular por enquanto (regra decidida em 2026-12-02 no caso var-01 da 8.9). Volta a pedir o dado, e o estado continua coletando_info |
| ag-02 | aguardando_confirmacao, quinta às 14h | quanto vai ser? | responde o preço. A confirmação continua pendente, sem confirmar nem cancelar |
| ag-03 | coletando_info, pediu a data de nascimento | 12/03/1990. ah, e onde fica? | registra a data e responde o endereço |
| ag-04 | aguardando_confirmacao, quinta às 14h | tem estacionamento la? | diz que não tem a informação e, na mesma mensagem, repete a confirmação, sem oferecer encaminhamento. A ação pendente continua a mesma |

Texto do ag-04, decidido em 2026-12-02: "Não tenho essa informação por aqui. Sobre seu agendamento: posso confirmar {resumo_da_acao}?" com as opções "1 Confirmar" e "2 Não confirmar".

Decidido em 2026-12-08: os casos ag-01 a ag-04 viram testes de integração depois das tarefas 9.5 e 9.6.

Origem: casos do desenvolvedor para a tarefa 8.9, em 2026-12-02.

### P-067

Responder perguntas de convênio por uma ferramenta determinística, com três saídas: aceito, não aceito e plano desconhecido. Avaliar se a tabela `convenios` passa a guardar os planos de cada convênio. Hoje o prompt da resposta administrativa diz que a lista de convênios é completa para o convênio, e que o plano específico de um convênio da lista fica sem informação, mas isso depende de o modelo seguir a regra (caso par-01 da avaliação 8.9).

Decidido em 2026-12-08: verificar_convenio é uma função do código usada na resposta administrativa, não exposta ao modelo. Os planos específicos continuam sem informação.

Origem: terceira execução do grupo de ajuste da tarefa 8.9, decidida pelo desenvolvedor em 2026-12-02.

### P-068

Prioridade alta. Na 4ª rodada de ajuste da 8.9 (prompt `861f5d635f33`), o par-03 ("vcs abrem no feriado de carnaval?") recebeu `tem_informacao` verdadeiro numa resposta que diz não ter a informação. O texto do modelo foi honesto, mas o paciente recebeu esse texto em vez da mensagem fixa de sem informação. A garantia do texto fixo depende dessa marcação do modelo. Avaliar uma conferência no código, como uma segunda chamada ou uma regra sobre a resposta, antes do piloto. O mesmo padrão apareceu na validação, no sem-04 (elevador e acessibilidade), que ainda acrescentou o endereço.

Ideia registrada para a etapa 9, sem implementação: em vez de confiar só na marcação, a saída do modelo traz os fatos da ficha que ele usou. Se nenhum deles cobre a pergunta, o sistema trata a resposta como sem informação.

Decidido em 2026-12-08: os itens do bloco da clínica ganham IDs estáveis, e o esquema de saída ganha fatos_usados (lista de IDs). Se tem_informacao for verdadeiro com lista vazia ou com um ID inexistente, o sistema responde a mensagem fixa de sem informação. Uma chamada só. Executar logo após a tarefa 9.4. O prompt passou a dizer que afirmar não ter a informação não é ter informação, e nesse caso tem_informacao é false.

Fechamento: a rede garante que a resposta cite ao menos um fato real do bloco, não o aterramento frase a frase. O par-03 ainda pode citar o ID horarios e dizer que não sabe do feriado, e o sem-04 ainda pode citar o endereço. Critério: se o par-03 ou o sem-04 passarem pela rede na reexecução com LLM real, a P-068 é reaberta.

Origem: quarta execução do grupo de ajuste da tarefa 8.9, decidida pelo desenvolvedor em 2026-12-02.

### P-069

Na 4ª rodada de ajuste da 8.9, a resposta do par-01 sugeriu por conta própria "checar isso direto com a clínica pelo WhatsApp", o que repete a oferta de encaminhamento que o sistema acrescenta. Reprovado na revisão manual, falha leve. O prompt não pede canal de contato, e a etapa 9 decide se a regra entra no prompt ou numa conferência no código.

Decidido em 2026-12-08: regra no prompt proibindo sugerir outro canal, com a [P-068](#p-068) como rede de segurança.

Origem: revisão manual do par-01 pelo desenvolvedor, em 2026-12-02.

### P-070

Pendência leve. Na validação da 8.9, a resposta do FAQ-05 escreveu "o atendente verifica a agenda" onde a base diz "o agente". Isso pode dar a entender que quem responde é uma pessoa. Conferir se fica claro ao paciente que o atendimento é automatizado.

Decidido em 2026-12-08: usar "agente" no prompt, e a primeira mensagem da conversa informa que o atendimento é automatizado.

Origem: validação da tarefa 8.9, decidida pelo desenvolvedor em 2026-12-02.

### P-071

Remarcação ausente da lista de ferramentas da tarefa 9.1.

Decidido em 2026-12-08: ferramenta propor_remarcacao (agendamento_id, novo_inicio), com o mesmo profissional e o mesmo serviço (servico.remarcar). Trocar de profissional é um novo agendamento, e o antigo só é cancelado se o paciente pedir, com confirmação própria.

Origem: revisão do diagnóstico pelo desenvolvedor, em 2026-12-08.

### P-072

Entrega dos dados do paciente coletados durante a conversa.

Decidido em 2026-12-08: ferramenta registrar_dados_paciente, só no estado coletando_info, com lista fixa de campos (nome, data_nascimento, convenio), sem CPF. Os valores são validados pelo código (data válida, convênio do tenant), guardados em colunas da conversa durante a coleta, copiados para o agendamento na confirmação e apagados se a conversa volta a idle ou a ação expira.

Na confirmação, o código resolve o convênio no cadastro do tenant e grava o nome autorizado em `paciente_convenio`. O ciclo de limpeza e retenção durante a suspensão segue o [ADR 0016](./decisions/0016-acao-pendente-da-conversa.md).

Origem: revisão do diagnóstico pelo desenvolvedor, em 2026-12-08.

## Etapa 9.5

### P-014

O cancelamento fora da janela com política `handoff` abre o handoff direto desde a etapa 5. Pela decisão 27, ele passa a oferecer o encaminhamento, e o agendamento continua ativo se o paciente recusar (revisão de 2026-11-26 do [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md)).

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-26, decisão 27).

### P-015

Aresta `idle -> aguardando_confirmacao` em `app/core/estados.py`, usada pelas ofertas da decisão 27 (revisão de 2026-11-26 do [ADR 0003](./decisions/0003-grafo-de-transicoes.md)). Até lá, o grafo executável não tem a aresta.

Origem: seção Pendências do status.md, [ADR 0003](./decisions/0003-grafo-de-transicoes.md) (revisão de 2026-11-26).

### P-016

Usar `validar_transicao` em toda escrita de estado (C4). Hoje nenhum código muda o estado de uma conversa, só a cria no estado inicial. A primeira escrita dirigida pela classificação é a da 9.5.

Origem: seção Pendências do status.md, C4 do [plano da rodada 3](./arquivo/diagnosticos/2026-11-18-plano-rodada3.md).

### P-017

Na regra de prioridade, o tratamento da urgência inclui a oferta de avisar o profissional, em mensagem separada depois da mensagem de urgência, exceto com `human_mode` ativo ou em conversa já em `escalada`. A oferta faz parte do tratamento da urgência e não é outra intenção. As demais intenções continuam descartadas. A oferta entra na tarefa 9.5. Na tarefa 7.5, só a mensagem de urgência sai.

Origem: [ADR 0012](./decisions/0012-saida-da-classificacao.md) (revisão de 2026-11-26, decisões 13, 22 e 27), resumo da etapa 7 no status.md ("as ofertas ficam para a 9.5").

## Etapa 10

### P-018

Enviar o esforço de raciocínio à API (por exemplo `low` na classificação) ou remover o campo `esforco` da `ConfigLLM`. Hoje o `AnthropicClient.completar` guarda o campo mas não o envia, e o `claude-haiku-5-5` usa o esforço padrão `medium`, com raciocínio adaptativo sempre ligado e tokens de raciocínio dentro de `max_tokens` ([ADR 0010](./decisions/0010-llmclient.md)). Fica na 10 porque trocar o padrão `medium` por `low` troca qualidade por custo e latência, e isso precisa da medição da suíte de avaliação.

Origem: seção Pendências do status.md, [ADR 0010](./decisions/0010-llmclient.md) (Configuração e revisão de 2026-11-26, que ainda citam a etapa 7).

### P-019

Urgências detectadas só pelo LLM são candidatas à regra, porque com `human_mode` ativo só a regra classifica ([ADR 0012](./decisions/0012-saida-da-classificacao.md)). Da rodada 1 da avaliação, pelos princípios de [`regra.py`](../app/classification/regra.py). Recomendadas: UR-08 (garganta fechando), UR-10 (um lado do corpo fraco, o caso do AVC), UR-11 (fala enrolada), UR-14 (engolir produto tóxico), UR-21 (dormir e não acordar), UR-26 (gestação com sangramento), UR-27 (uma palavra entre "sangramento" e "que não para"), UR-28 (infarto no presente) e UR-30 (normalizar "n" para "nao"). Com restrição, pelo risco de falso positivo: UR-07 (lábios roxos), UR-18 (acabar com tudo), UR-39 ("to sem ar", só no presente), UR-42 (terceira pessoa de "não consigo mexer") e UR-44 (sumir pra sempre). Não recomendadas: UR-03 (erro de digitação), UR-16 ("cartela inteira" também é o uso normal do anticoncepcional), UR-32 (combinação específica demais), UR-33 ("não responde quando chamo" também se diz da clínica) e UR-36 ("desmaiou" sozinho fica de fora de propósito). Cada padrão novo entra com um caso positivo e um negativo.

Origem: seção Pendências do status.md.

### P-020

O LLM acrescenta `clinico_bloqueado` quando a mensagem traz um sintoma e um pedido de agendamento ou de serviço, com confiança de até 0,90: AG-19, MI-15, AG-08 e NU-10 na rodada 1 e NX-090 na rodada 2. Em mensagens parecidas não acrescenta (AG-09, AG-21 e NX-089). A decisão 4 do [guia](./guias_respostas/guia_respostas.md) vale, com a linha AG-09 da planilha: sintoma com pedido de marcar é `agendamento`, sem `clinico_bloqueado`. O prompt tem duas definições que valem ao mesmo tempo, o exemplo de `sintoma` ("estou com dor nas costas") e a exceção do `agendamento`, presa a "pedir para marcar". Na etapa 10, o prompt precisa de um exemplo explícito desse caso, já que até o gabarito humano errou (NX-089 e NX-090, corrigidos em 2026-12-01).

Origem: seção Pendências do status.md.

### P-021

Subtipo das perguntas de diagnóstico. Quando a mensagem descreve um sintoma e pergunta o que pode ser ("o que pode ser essa dor", "será micose?", "isso é reação?"), o LLM devolve `sintoma` em vez de `pergunta`: CB-12, CB-19, CB-20 e MI-12 na rodada 1 e NX-059, NX-064, NX-070 e NX-074 na rodada 2. O exemplo de `pergunta` no prompt só fala de remédio, e o prompt manda usar `sintoma` na dúvida. A regra trata essas formas como pergunta. O impacto é só o texto da oferta (decisões 22 e 27 do guia).

Origem: seção Pendências do status.md.

### P-022

O erro de subtipo não aparece no recall por categoria. Ele precisa de métrica própria na etapa 10.

Origem: [ADR 0012](./decisions/0012-saida-da-classificacao.md) (Subtipo de `clinico_bloqueado` e Consequências). Relacionada à P-021.

### P-023

Falsos positivos de urgência, só nos casos do desenvolvedor: NX-069 ("fisgadas no peito de vez em quando", 0,60) e NX-073 ("tomei o dobro da dose sem querer", 0,50, no limite exato). Com urgência, só a mensagem de urgência sai, e a pergunta clínica fica sem a oferta. As urgências da rodada 1 vieram do LLM com 0,85 ou mais, mas eram casos escritos pelo Claude. Dado para calibrar o limite de 0,5 (Q-06), sem mudança agora.

Origem: seção Pendências do status.md.

### P-024

Limite de 0,7 em `administrativo` e `agendamento`. A AD-12 ("vcs fazem exame de sangue?") teve `administrativo` 0,60 e virou `ambiguo`. Calibrar com a Q-06.

Origem: seção Pendências do status.md, [ADR 0012](./decisions/0012-saida-da-classificacao.md) (Limites de confiança), resumo da etapa 7 no status.md ("a calibração dos limites").

### P-025

Definições de produto antes de ajustar o prompt. Se o preparo de exame ("precisa estar em jejum?", MI-08) é administrativo. Se o andamento do exame do próprio paciente ("o resultado do meu exame já saiu?", AD-11) é administrativo, já que a definição do prompt fala de informação igual para qualquer paciente. Se a pergunta sobre como funciona o agendamento ("ordem de chegada ou tem que agendar?", NX-014) é administrativo ou agendamento. Se o erro de dose (NX-073) é urgência, o que pede também a revisão clínica da etapa 20.5.

Origem: seção Pendências do status.md.

### P-026

Casos de urgência independentes, escritos pelo desenvolvedor, ainda faltam. O recall de 100% vem só de casos gerados pelo Claude, como o prompt e a regra, e a rodada 2 não tem urgência. O desenvolvedor traz esses casos, inclusive indiretos e com erro de digitação, antes de qualquer ajuste de prompt, regra ou limite.

Origem: seção Pendências do status.md.

### P-027

8 variações `clinico_bloqueado` da aba Guia de respostas da [planilha](./guias_respostas/guia_respostas.xlsx) não são reconhecidas pela regra e dependem do LLM, como "é só sua opinião" (DV-03) e "qual a dose?" (CB-01), conferido em 2026-11-26. Com `human_mode` ativo, só a regra classifica, então essas mensagens não seriam auditadas. São candidatas ao conjunto de avaliação e à regra.

Origem: seção Pendências do status.md.

### P-028

Persistir tokens, latência e modelo de cada chamada ao LLM numa tabela, com policy, `TABELAS_TENANT` e testes de isolamento. Na etapa 6 eles vão só ao log estruturado ([ADR 0010](./decisions/0010-llmclient.md)).

Origem: seção Pendências do status.md, [ADR 0010](./decisions/0010-llmclient.md) (Log).

### P-063

A clínica fictícia não tem serviço com `tipo_preco` diferente de `fixo`. Nenhum caso da avaliação 8.9 exercita "a partir de" nem "valor definido após avaliação". A ficha formata os dois tipos, coberto só por teste unitário. Acrescentar um serviço desses e os casos dele, sem mudar a clínica fictícia atual, ou um segundo tenant de avaliação.

Origem: revisão dos casos da tarefa 8.9 pelo desenvolvedor, em 2026-12-02.

### P-065

Completar a ficha e a carga da clínica fictícia com o que está no [clinica.md](./fake_clinic/clinica.md) e não chega ao agente. Prioridade: o atendimento particular (§7), que a ficha mostra só como preço, sem a palavra "particular", e o que a clínica não faz (§3: exames de imagem, cirurgias e internações). Depois, o resto levantado em 2026-12-02: telefones e e-mail, que estão em `clinicas` mas fora da ficha, o telefone de plantão na confirmação do cancelamento (§10), as descrições das especialidades (§4), os dias de cada profissional (§5), feriados e recepção (§6), a conferência do plano pela recepção (§7), os canais de agendamento (§8), a confirmação um dia antes (§11), a infraestrutura (§12) e as políticas (§14).

Ao mudar a ficha ou a carga, reconferir o esperado de todos os casos de `eval/casos_respostas.csv`. O par-03 (feriado) e o sem-04 (acessibilidade) podem mudar de categoria, e o var-01 passa a poder citar o particular.

Origem: conferência dos casos da tarefa 8.9 contra o `clinica.md`, decidida pelo desenvolvedor em 2026-12-02.

### P-066

Avaliar um juiz por LLM no lugar da conferência por trechos de texto da avaliação das respostas (`eval/avaliar_respostas.py`). Na primeira execução da 8.9, o var-01 respondeu certo ("A Unimed não está na lista") e foi reprovado porque a conferência só aceitava "não atend", "não aceit" e "não trabalh". A lista de alternativas cresce a cada redação nova do modelo. O juiz custa uma chamada a mais por caso e também precisa ser avaliado.

Origem: primeira execução do grupo de ajuste da tarefa 8.9, decidida pelo desenvolvedor em 2026-12-02.

## Etapa 11

### P-029

Tempo de espera da confirmação do lembrete, numa coluna de `clinicas` ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md).

## Etapa 12

### P-030

Reduzir os grants ao uso real, só com pedido explícito e ADR (regra 21 do CLAUDE.md). Inclui os grants de `app_clinicas` (item A4 do [plano](./arquivo/diagnosticos/2026-11-18-plano-rodada3.md)), mantendo o UPDATE em `jobs` pelo ADR 0008, e os de `worker_jobs`, mais amplos que o uso, como o INSERT em `log_auditoria` e na sequência dela, sem uso no código ([ADR 0002](./decisions/0002-contas-de-banco.md)). Fica na 12, que endurece o isolamento, para as roles chegarem ao Supabase (etapa 15) já com o mínimo. Inclui revisar o INSERT de `app_clinicas` em `clinicas`: desde a tarefa 8.6, quem cria a clínica é a conta de administração (passo 1 de `scripts/carregar_clinica_ficticia.py`), e a aplicação não cria tenant.

Origem: seção Pendências do status.md, A4 do [plano da rodada 3](./arquivo/diagnosticos/2026-11-18-plano-rodada3.md), [ADR 0002](./decisions/0002-contas-de-banco.md) (Consequências), [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md) (Consequências).

### P-031

Ao reduzir os grants (item acima), o teste de FKs pelo catálogo passa a usar `pg_attribute` em vez de `information_schema.columns`, que só lista colunas com privilégio da role (B15 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md)).

Origem: seção Pendências do status.md, B15 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md). O "item acima" é a P-030.

### P-032

Índices das colunas filhas das FKs, índice parcial da fila e retenção de jobs (C1 e C5).

Origem: seção Pendências do status.md, C1 e C5 do [plano da rodada 3](./arquivo/diagnosticos/2026-11-18-plano-rodada3.md), [ADR 0007](./decisions/0007-fks-compostas-por-tenant.md) (Consequências).

### P-033

Teste de UPDATE que move uma linha própria para outra clínica (`SET tenant_id`), recusado pelo WITH CHECK da policy (C9 da rodada 4).

Origem: seção Pendências do status.md, C9 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md).

## Etapa 13

### P-034

Não abrir handoff novo se já houver um aberto para a mesma conversa, motivo e agendamento. Na 5.4 cada pedido grava uma linha.

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-24).

### P-035

Na remarcação fora da janela, o novo horário não é validado antes de abrir o handoff.

Origem: seção Pendências do status.md.

### P-036

`handoffs` mistura `responder_ate` (timestamptz) com `criada_em`, `notificado_em`, `assumido_em` e `devolvido_em` (timestamp sem fuso). Resolver antes de comparar o prazo com esses instantes (C10 da rodada 4).

Origem: seção Pendências do status.md, C10 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md).

### P-037

`log_auditoria.criada_em` é timestamp sem fuso. O código grava UTC desde a 7.4. Trocar para `timestamptz` junto com o C10 ([ADR 0013](./decisions/0013-conteudo-da-auditoria.md)).

Origem: seção Pendências do status.md, [ADR 0013](./decisions/0013-conteudo-da-auditoria.md) (Consequências). O C10 é a P-036.

### P-038

A mensagem morta fica registrada em `jobs`, com `status = 'dead'` e `last_error`. O aviso à recepção sobre mensagens mortas fica para o handoff da etapa 13.

Origem: [ADR 0005](./decisions/0005-ordem-por-conversa.md) (Consequências). Relacionada à P-007.

## Etapa 13.1

### P-039

O handoff de `configuracao_invalida` é alerta de operação e não leva a conversa para `escalada` nem para `human_mode` (seção 8.4 da [arquitetura](./arquitetura/handoff.md#84-handoff-e-painel)).

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-26, decisão 27), seção 8.4 da [arquitetura](./arquitetura/handoff.md#84-handoff-e-painel).

## Etapa 14

### P-040

Textos próprios das mensagens fixas, numa tabela por clínica e tipo de mensagem, mantido o conteúdo mínimo da urgência ([ADR 0014](./decisions/0014-configuracao-da-clinica.md)).

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md), [ADR 0012](./decisions/0012-saida-da-classificacao.md) (revisão de 2026-12-01), [guia de respostas](./guias_respostas/guia_respostas.md).

### P-041

Preenchimento dos dados pela clínica, com revisão do nosso time antes de entrar no banco (revisão de 2026-12-01 do [ADR 0014](./decisions/0014-configuracao-da-clinica.md)). As tabelas guardam só o conteúdo aprovado, e o que a clínica envia fica num registro de revisão separado. A categoria `permitido` ou `bloqueado` do texto livre é definida pelo nosso time, nunca pela clínica, e o texto só entra no contexto depois de aprovado.

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md) (revisão de 2026-12-01).

### P-042

Limite de tamanho no preenchimento, por entrada e no total, alinhado ao gatilho de 8.000 tokens do [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md).

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md) (revisão de 2026-12-01).

### P-043

Histórico das aprovações, com quem aprovou, quando, o valor anterior e o novo, para responder por uma informação errada dada pelo agente.

Origem: seção Pendências do status.md, [ADR 0014](./decisions/0014-configuracao-da-clinica.md) (revisão de 2026-12-01).

### P-044

Feriados e outros dias sem expediente da clínica, que afetam a ficha e a disponibilidade.

Origem: seção Pendências do status.md.

### P-045

Validar o nome do fuso ao gravar a configuração da clínica.

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (Decisão, Q-23).

### P-046

Com entradas fora da fila, um `23P01` contra agendamento do próprio contato, sobreposto e com outro início, dá `HorarioIndisponivel` em vez de `AgendamentoDuplicado`, tanto na criação quanto na remarcação. Na remarcação o antigo continua ativo, porque o erro sobe pelo SAVEPOINT. Faz parte da ressalva sobre entradas fora da fila na seção 7 da [arquitetura](./arquitetura/modelo-de-dados.md#7-modelo-de-dados).

Origem: seção Pendências do status.md, seção 7 da [arquitetura](./arquitetura/modelo-de-dados.md#7-modelo-de-dados).

## Etapa 15

### P-047

`ON DELETE SET NULL (mensagem_id)` exige Postgres 15 ou mais. Conferir a versão do Supabase na tarefa 15.2 (C11 da rodada 4).

Origem: seção Pendências do status.md, C11 da [rodada 4](./arquivo/diagnosticos/2026-11-24-rodada4.md), [ADR 0007](./decisions/0007-fks-compostas-por-tenant.md) (revisão de 2026-12-01, tarefa 7.4).

## Etapa 16

### P-048

No Bedrock, a versão 2026-10-21 só vale para modelos Claude 4.7 em diante. Conferir o modelo do `BedrockClient` na etapa 16.

Origem: [ADR 0010](./decisions/0010-llmclient.md) (Restrições da versão 2026-10-21 que afetam o contrato).

## Etapa 17

### P-049

ADR do provedor de transcrição de áudio (Whisper local no estudo, Amazon Transcribe no MVP).

Origem: seção Pendências do status.md, [guia de respostas](./guias_respostas/guia_respostas.md), seção 8.1 da [arquitetura](./arquitetura/fluxo-mensagem.md#81-mensagem-recebida), tarefa 17.6 de [etapas.md](./etapas.md).

### P-050

Derivar o `tenant_id` do número de destino no webhook (A7), e envio de WhatsApp como job novo, com idempotência no provedor (ADR 0008).

Origem: seção Pendências do status.md, A7 do [plano da rodada 3](./arquivo/diagnosticos/2026-11-18-plano-rodada3.md), [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md) (Consequências).

### P-051

Entregar pelo canal as mensagens gravadas em `mensagens` com `direcao = 'saida'`. Desde a 7.5 a mensagem de urgência é só gravada, e nenhuma chega ao paciente no estudo. Hoje nada marca se uma saída foi entregue. Decidir em ADR onde fica o estado de entrega (o job de envio ou uma coluna em `mensagens`) e impedir que as saídas gravadas antes da 17 sejam entregues de uma vez quando o envio for ligado. Opções e riscos na revisão de 2026-12-01 do [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md).

Origem: seção Pendências do status.md, resumo da etapa 7 no status.md, [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md) (revisão de 2026-12-01, tarefa 7.5).

### P-052

A ordem vale entre jobs já gravados. O `id` é gerado no INSERT, e duas transações de enfileiramento concorrentes podem gravar em ordem diferente da ordem dos ids. Nesse caso, o job de `id` menor gravado por último pode ser processado depois do maior. O CLI grava de forma sequencial, então isso não ocorre no estudo. O webhook da etapa 17 precisa revisitar este ponto, com o horário da mensagem enviado pela Meta.

Origem: [ADR 0005](./decisions/0005-ordem-por-conversa.md) (Consequências).

## Etapa 17.5

### P-053

A deduplicação da entrada em [`queue.py`](../app/jobs/queue.py) não filtra por `direcao`. Uma entrada com o mesmo id de uma saída já gravada seria descartada como duplicata, sem processamento. Isso é impossível com os formatos atuais: o CLI gera UUID4 e a saída é UUID5, e o caractere de versão do UUID difere. Reavaliar quando a entrada vier do WhatsApp, junto com a deduplicação por `(tenant_id, id)` (apontamento do `rls-reviewer` na 7.5).

Origem: seção Pendências do status.md.

## Etapa 20.5

### P-054

O texto próprio das mensagens fixas mantém o conteúdo mínimo obrigatório da urgência (seção 8.3 da [arquitetura](./arquitetura/escopo-clinico.md#83-escopo-clínico)) e passa pela revisão clínica da tarefa 20.5.

Origem: [ADR 0014](./decisions/0014-configuracao-da-clinica.md) (Consequências), resumo da etapa 7 no status.md ("a revisão clínica dos textos fica para a 20.5"). Relacionada à P-040.

## Sem etapa definida

### P-073

Criar um varredor de pendências expiradas que nunca receberam outra mensagem. Elas são limpas quando a conversa volta a ser processada, mas, enquanto permanecerem gravadas, podem impedir a exclusão de profissional ou serviço pelas FKs. Candidata à etapa 11.

### P-055

LGPD: a exclusão do titular que apague agendamentos precisa tratar antes os handoffs que apontam para eles (FK `NO ACTION`).

Origem: seção Pendências do status.md, [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md) (revisão de 2026-11-24).

### P-056

A exclusão do titular não precisa apagar a auditoria, porque ela não tem conteúdo nem telefone. Se a política de LGPD exigir apagar também a referência, `dados->>'mensagem_id'` localiza as linhas.

Origem: [ADR 0013](./decisions/0013-conteudo-da-auditoria.md) (Consequências). Relacionada à P-055.

### P-057

O banco não garante que o `mensagem_id` e o `mensagem_saida_id` em `log_auditoria.dados` são do mesmo tenant da linha. Hoje isso depende de o processamento ler a mensagem do job sob RLS e gravar a saída no tenant do job, na mesma transação, antes da auditoria. Reforço possível: a função de gravação receber a mensagem já lida e a saída já gravada, em vez dos ids soltos (revisões de 2026-12-01 do [ADR 0007](./decisions/0007-fks-compostas-por-tenant.md) e [ADR 0013](./decisions/0013-conteudo-da-auditoria.md)).

Origem: seção Pendências do status.md, [ADR 0007](./decisions/0007-fks-compostas-por-tenant.md) e [ADR 0013](./decisions/0013-conteudo-da-auditoria.md) (revisões de 2026-12-01).

### P-058

Outros erros permanentes, como o payload sem `contato_telefone`, ainda consomem as 3 tentativas.

Origem: seção Pendências do status.md.

### P-059

`55P03` na gravação de agendamento, seja esperando o lock da agenda do profissional, seja na verificação da constraint, vira `ConcorrenciaNaAgenda` desde 2026-11-25 ([ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md)), e o job tenta de novo. O `55P03` do lock da conversa continua sem tratamento próprio.

Origem: seção Pendências do status.md, [ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md).

### P-060

`traduzir_erro` é chamado duas vezes na falha, em `_logar_falha` e no `raise` de `anthropic_client.py`, com o mesmo cálculo para o log e para o erro. Calcular uma vez e reaproveitar.

Origem: tabela "Redundância e itens sem uso" da [rodada 5](./arquivo/diagnosticos/2026-11-25-rodada5.md), escrita aqui em frase a partir das colunas da tabela.

### P-061

Uma fixture de sessão que confere o login de `app_clinicas` e de `worker_jobs` antes da suíte e, se falhar, interrompe com a mensagem "rode `python -m scripts.definir_senhas`", sem mostrar a senha. Isso troca 93 falhas por uma mensagem clara.

No [README](../README.md), deixar explícito que `definir_senhas` deve rodar de novo depois de mudar o `.env` ou de recriar o volume.

Origem: P3 do [diagnóstico da instabilidade dos testes de concorrência](./arquivo/diagnosticos/2026-11-25-instabilidade-concorrencia.md).

### P-062

`horarios_funcionamento`, `convenios` e `conhecimento_clinica` não têm `UNIQUE (tenant_id, id)`, porque nenhuma tabela aponta para elas. Se uma tarefa criar FK para uma delas, como um vínculo entre serviço e convênio ou o registro de revisão da etapa 14, a migration e o model acrescentam a UNIQUE (`uq_convenios_tenant_id_id` ou equivalente) e a FK é composta por tenant ([ADR 0007](./decisions/0007-fks-compostas-por-tenant.md)).

Origem: revisões do `rls-reviewer` das tarefas 8.5 e 8.6, em 2026-12-02.

## Resolvidas

Uma linha por pendência resolvida, no formato `| P-NNN | AAAA-MM-DD | resumo curto | link do commit ou do ADR |`.

Nenhuma até agora.
