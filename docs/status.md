```
Papel: Índice de entrada único da documentação, com a etapa ativa, a próxima tarefa e o mapa dos documentos.
Entrada: docs/status.md
Relaciona-se com: pendencias.md, verificacao.md, etapas.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, guias_respostas/guia_respostas.md, arquivo/README.md
```

# Status do projeto

Estado verificado em 2026-12-01. O histórico detalhado de cada mudança fica no git log e nos [ADRs](./decisions/README.md).

## Onde estamos

**Etapas 0 a 7 concluídas. A etapa 7 foi fechada em 2026-12-01. Próxima etapa: [8, conteúdo da clínica no contexto](./etapas/etapa-08.md), ainda não iniciada.** O MVP não usa RAG com embeddings ([ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md)). A etapa 11 também já tem as dependências cumpridas ([etapas](./etapas.md)).

| Etapa  | Estado        |
| ------ | ------------- |
| 0 a 7  | concluídas    |
| 8 a 21 | não iniciadas |

O resumo do fechamento da etapa 7 está em [etapas/concluidas.md](./etapas/concluidas.md#etapa-7-classificação-mensagens-fixas-e-auditoria). O que está verificado e o que o código garante estão em [verificacao.md](./verificacao.md).

## Próxima tarefa

A etapa 8 começa pela tarefa 8.5, as tabelas dos dados administrativos do [ADR 0014](./decisions/0014-configuracao-da-clinica.md). Ela não usa serviço pago além da API da Anthropic na avaliação 8.9, que pede as duas aprovações da regra 22 do [CLAUDE.md](../CLAUDE.md).

As pendências de cada etapa estão em [pendencias.md](./pendencias.md). As que vêm antes da etapa 9 estão em [Antes da etapa 9](./pendencias.md#antes-da-etapa-9).

## Pendências de documentação

- Decidido em 2026-12-02 depois da segunda execução da 8.9 (mudança de desenho): o modelo pode dizer de forma neutra que não tem a parte não coberta, e o texto fixo acrescentado ao parcial passa a ser só a oferta de encaminhar, sem "não tenho essa informação". Afeta o [guia de respostas](./guias_respostas/guia_respostas.md) (decisão 2) e a divisão entre o texto do modelo e o texto fixo na revisão do [ADR 0010](./decisions/0010-llmclient.md). O prompt ganha a regra de que as listas da ficha (convênios, serviços e profissionais) são completas: item fora da lista é resposta ("não atende" ou "não oferece"). A regra "não mencione a parte não coberta", da versão `2aac8e6ca029`, foi revertida. Execuções do grupo de ajuste: [1ª](../eval/resultados/respostas_2026-12-02_1857.md) com `766e778ce6ca`, 17 de 19, e [2ª](../eval/resultados/respostas_2026-12-02_1902.md) com `2aac8e6ca029`, 17 de 19, com o var-01 virando parcial e o par-01 ainda citando a parte que falta. [3ª](../eval/resultados/respostas_2026-12-02_1906.md) com `94a7142e6be6`, 17 de 19: o var-01 passou, o par-01 virou resposta (o modelo tratou o plano como item fora da lista) e o FAQ-04 regrediu para parcial (citou um assunto que o paciente não perguntou). Para a 4ª e última rodada de ajuste, o prompt diz que a lista completa vale para o convênio e que o plano específico fica sem informação ([P-067](./pendencias.md#p-067)), e que só se fala do que falta quando foi perguntado. O par-01 passa a revisão manual até a [P-066](./pendencias.md#p-066), com a marca `[revisao manual]` na observação do caso.
- Regra decidida em 2026-12-02 (caso var-01 da 8.9): convênio fora da lista é resposta, e não sem informação. O agente diz que não atende o convênio pedido e lista os convênios da base, sem citar o particular enquanto a ficha não o mostrar ([P-065](./pendencias.md#p-065)). Afeta o [guia de respostas](./guias_respostas/guia_respostas.md).
- Decidido em 2026-12-02 (caso ag-04 da avaliação 8.9): pergunta sem informação com uma ação pendente de confirmação não oferece encaminhamento. A mensagem diz que não tem a informação e repete a confirmação, e a ação pendente continua a mesma: "Não tenho essa informação por aqui. Sobre seu agendamento: posso confirmar {resumo_da_acao}?" com as opções "1 Confirmar" e "2 Não confirmar". Vale para a etapa 9 (oferta com ação pendente), com os casos ag-01 a ag-04 na [P-064](./pendencias.md#p-064). Afeta o [guia de respostas](./guias_respostas/guia_respostas.md) (decisão 2) e a [etapa 9](./etapas/etapa-09.md).
- Tarefa 8.9, implementada em 2026-12-02 sem chamar a API: `eval/avaliar_respostas.py` e `eval/casos_respostas.csv`, com as colunas `grupo` (ajuste ou validação), `esperado` (resposta, parcial ou sem_informacao), `deve_conter` e `nao_deve_conter`, comparados sem acento e sem caixa só no texto do modelo. O teto de custo conta o cache gravado a 1,25 e o lido a 0,1 do preço de entrada. Os grupos dos 15 casos literais do FAQ foram sorteados com a semente 20261202, cerca de um terço de cada tipo para validação. Casos do desenvolvedor gravados em 2026-12-02, menos os do meio do agendamento ([P-064](./pendencias.md#p-064)). Nenhum caso exercita `tipo_preco` diferente de fixo ([P-063](./pendencias.md#p-063)). Primeira execução do grupo de ajuste rodada pelo desenvolvedor em 2026-12-02 ([relatório](../eval/resultados/respostas_2026-12-02_1857.md), versão do prompt `766e778ce6ca`): 17 de 19 certos, 0 de 4 invenções nas perguntas sem informação, 1.955 tokens gravados no cache e 35.190 lidos, custo de US$ 0,0016. Erros: var-01 (conferência estreita demais) e par-01 (o modelo citou a parte que falta). A validação ainda não rodou. Afeta o README (seção da avaliação) e [verificacao.md](./verificacao.md).
- Tarefa 8.8, decidida em 2026-12-02: `completar` ganha `contexto_cacheado`, que vai numa primeira mensagem `user` com `cache_control`, e `RespostaLLM` ganha `tokens_cache_escrita` e `tokens_cache_leitura`, também no log `llm_chamada`. `app/conhecimento/resposta.py` usa a saída `{resposta, tem_informacao, falta_informacao}`, com limite de 1.000 caracteres. Sem informação, saída inválida, recusa, corte e erro permanente viram `MENSAGEM_SEM_INFORMACAO`, e a pergunta coberta em parte recebe `MENSAGEM_SEM_INFORMACAO_PARCIAL`, com `{destino}` fixo em "a equipe da clínica" até a P-004. Teste real rodado pelo desenvolvedor em 2026-12-02 (`tests/llm_real/test_resposta_real.py`, `claude-haiku-5-5`, versão do prompt `766e778ce6ca`): 3 de 3 passaram. A primeira chamada gravou 1.955 tokens no cache, e a segunda e a terceira leram os 1.955. Estacionamento caiu em sem informação. Custo estimado em cerca de US$ 0,0004. O prefixo tem 3.785 caracteres, cerca de 1,9 caractere por token, e não os 3 da estimativa inicial da tarefa 8.7. A estimativa passou para 2 caracteres por token, e o "cerca de 24.000 caracteres" do [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md) passa a ser cerca de 16.000 na revisão do ADR. Afeta a revisão do [ADR 0010](./decisions/0010-llmclient.md), [componentes](./arquitetura/componentes.md), a seção 8.3 de [escopo clínico](./arquitetura/escopo-clinico.md#83-escopo-clínico), o [guia de respostas](./guias_respostas/guia_respostas.md) (texto da decisão 2) e [verificacao.md](./verificacao.md).
- Tarefa 8.7: `app/conhecimento/ficha.py` e `bloco.py`. Item sem dado fica fora da ficha, e sem nenhuma faixa de horário a ficha não fala de horário. O tamanho do texto permitido é estimado em 2 caracteres por token (era 3, corrigido em 2026-12-02 depois do teste real da 8.8), com os eventos de log `bloco_clinica` e `bloco_clinica_acima_do_limite`. Texto permitido da clínica fictícia medido: 1.101 caracteres, cerca de 551 tokens estimados. Afeta [componentes](./arquitetura/componentes.md) e [verificacao.md](./verificacao.md).
- Tarefa 8.6 (migration `f6c2d8a4b917`): `conhecimento_clinica` com `categoria` obrigatória e sem default e UNIQUE (`tenant_id`, `titulo`), e a carga da clínica fictícia em dois passos em `scripts/carregar_clinica_ficticia.py`, com tenant fixo. Afeta o [modelo de dados](./arquitetura/modelo-de-dados.md), [verificacao.md](./verificacao.md) e o README (como carregar a clínica fictícia).
- Tarefa 8.5 (migration `e3b7a1c9d402`): `horarios_funcionamento` com o tipo `faixa_horaria` e a EXCLUDE de faixas ativas sobrepostas, `convenios`, `clinicas.endereco`, `servicos.preco` em `Numeric(10,2)` e `servicos.tipo_preco` (`fixo`, `a_partir_de`, `sob_avaliacao`), decidido em 2026-12-02. A conversão do preço já está nas revisões do [ADR 0014](./decisions/0014-configuracao-da-clinica.md). Falta a `faixa_horaria` no ADR 0014, o [modelo de dados](./arquitetura/modelo-de-dados.md) e [verificacao.md](./verificacao.md).
- [`estudo.md`](./estudo.md), seção 4, cita um "endpoint de chat de teste" que nenhuma etapa prevê.
- Sobreposições entre [`estudo.md`](./estudo.md) e [`arquitetura/componentes.md`](./arquitetura/componentes.md), levantadas na fase 2 da reorganização, sem nada apagado:
  - Repetidos: tabela de stack, interfaces e classes concretas, ponto de troca na migração, rede do banco, as duas travas e a fila, segredos, embeddings e pgvector.
  - Divergentes: o estudo cita o endpoint de chat de teste (item acima) e o Sonnet na etapa 10, e a arquitetura não. A tabela `usuarios_painel` e o nome do painel do MVP diferem. O estudo diz log estruturado sem "no Postgres". O estudo lista "notificação" como interface, e a arquitetura não tem essa interface. O estudo diz que o worker usa BYPASSRLS sem restrição, e a arquitetura e o [ADR 0002](./decisions/0002-contas-de-banco.md) restringem `worker_jobs` à fila. A estrutura do repositório é uma referência circular entre os dois.
  - Canônico sugerido: `componentes.md` para stack, interfaces, estrutura do código, credenciais e rede. `estudo.md` para o escopo do estudo e do MVP, os cuidados da migração e o critério de pronto.

## Mapa

- [`pendencias.md`](./pendencias.md): todas as pendências, por etapa, com P-NNN. Abrir ao planejar uma etapa ou ao resolver uma pendência.
- [`verificacao.md`](./verificacao.md): o que está verificado e o que o código garante. Abrir ao fechar uma etapa ou ao conferir uma garantia.
- [`etapas.md`](./etapas.md): plano de construção, etapas 0 a 21. Abrir para a especificação da etapa ativa.
- [`estudo.md`](./estudo.md): escopo, premissas e orçamento do estudo. Abrir em dúvida de escopo ou de custo.
- [`arquitetura.md`](./arquitetura.md): decisões técnicas, modelo de dados e questões em aberto. Abrir só a seção pertinente à tarefa.
- [`principios.md`](./principios.md): princípios e como são verificados.
- [`guias_respostas/guia_respostas.md`](./guias_respostas/guia_respostas.md): guia de respostas do agente, com as 26 decisões aprovadas e a planilha [`guia_respostas.xlsx`](./guias_respostas/guia_respostas.xlsx). Abrir em tarefa que muda o que o agente responde.
- [`decisions/README.md`](./decisions/README.md): ADRs 0001 a 0015. Abrir o ADR citado pela tarefa.
- [`fake_clinic/clinica.md`](./fake_clinic/clinica.md), [`fake_clinic/FAQ.md`](./fake_clinic/FAQ.md) e [`fake_clinic/pergs_bloqueadas.md`](./fake_clinic/pergs_bloqueadas.md): base fictícia (clínica com equipe e recepção)
- [`fake_clinic/consultorio_solo.md`](./fake_clinic/consultorio_solo.md): segundo tenant fictício, consultório de um profissional só, sem recepção, para testar as regras da etapa 5 nos dois cenários
- [`arquivo/README.md`](./arquivo/README.md): registro histórico, com os diagnósticos já convertidos em P-NNN. Não abrir sem uma tarefa que cite um deles.
