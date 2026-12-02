```
Papel: Especificação da etapa 8, conteúdo da clínica no contexto.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 8: conteúdo da clínica no contexto

- **Depende de:** etapas 2 e 6.
- **Base:** [ADR 0014](../decisions/0014-configuracao-da-clinica.md), [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md), seção 8.3 da [arquitetura](../arquitetura/escopo-clinico.md#83-escopo-clínico) e as decisões 2 e 20 do [guia de respostas](../guias_respostas/guia_respostas.md).
- **Objetivo:** responder dúvidas administrativas com os dados e o texto da própria clínica, sem embeddings, com a qualidade medida por casos de avaliação.
- **Tarefas:**
  - 8.1 a 8.4 removidas pelo [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md): cliente de embeddings, divisão em trechos, busca por similaridade e teste de recuperação.
  - 8.5 tabelas dos dados administrativos do [ADR 0014](../decisions/0014-configuracao-da-clinica.md): `horarios_funcionamento`, `convenios` e `clinicas.endereco`, e `servicos.preco` em `Numeric(10,2)`. As tabelas novas recebem a policy `isolamento_tenant`, entram em `TABELAS_TENANT` e têm testes de isolamento.
  - 8.6 tabela `conhecimento_clinica`, com uma linha por entrada de texto livre (título, conteúdo e `categoria` permitido ou bloqueado), pronta para receber uma coluna de embedding sem reestruturar. Carga da clínica fictícia a partir do [FAQ](../fake_clinic/FAQ.md), só com as entradas de texto livre, e uma entrada bloqueada de teste.
  - 8.7 montagem do bloco da clínica: a ficha estruturada, gerada pelo código a partir das tabelas, e o texto permitido inteiro, filtrados por `tenant_id` e por categoria na consulta, antes do prompt. O tamanho em tokens é medido, com aviso acima do limite do [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md).
  - 8.8 resposta administrativa pelo LLM, com o bloco injetado pelo código e com prompt caching. Sem a informação, o agente diz que não tem e oferece as duas opções da decisão 2, sem inventar. A ligação ao worker e a oferta com ação pendente ficam na etapa 9.
  - 8.9 avaliação das dúvidas administrativas com casos: as perguntas do FAQ, variações e perguntas sem informação, com a conferência determinística do que a resposta deve e não deve conter. Execução paga, com as duas aprovações da regra 22 do [CLAUDE.md](../../CLAUDE.md).
- **Código:** `app/conhecimento/`, `eval/`, `tests/isolation/`, `tests/unit/`.
- **Critério de pronto:**
  - o bloco da clínica nunca traz texto de outro tenant, verificado pela conta `app_clinicas`.
  - texto com categoria bloqueado nunca entra no contexto, verificado por teste com um marcador, sem chamar a API.
  - dado com tabela própria não aparece no texto livre da clínica fictícia.
  - o tamanho do texto permitido da clínica fictícia é medido e fica abaixo do limite do [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md).
  - a avaliação das dúvidas administrativas é registrada, com o acerto, a ausência de invenção nas perguntas sem informação, os tokens e o custo.
- **Fora do escopo:** embeddings e busca por similaridade ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)), o envio da resposta pelo worker e a oferta com ação pendente (etapa 9) e a edição do conteúdo pela clínica (etapa 14).
- **Resumo do fechamento, em 2026-12-02:**
  - **O que entrega.** Os dados administrativos da clínica em tabelas ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)), o texto livre em `conhecimento_clinica`, a carga da clínica fictícia e o bloco da clínica (ficha e texto permitido) montado pelo código e enviado ao LLM em cache. A resposta a dúvidas administrativas segue a decisão 2 do [guia](../guias_respostas/guia_respostas.md), com mensagem fixa quando não há informação ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)).
  - **Decisões principais.** `tipo_preco` e `faixa_horaria` (revisões do ADR 0014), carga em dois passos, estimativa de 2 caracteres por token (revisão do ADR 0015), `contexto_cacheado` e a divisão entre o texto do modelo e o texto fixo (revisão de 2026-12-02 do [ADR 0010](../decisions/0010-llmclient.md)). Listas da ficha completas, com o plano de convênio como falta de informação.
  - **Validação.** Teste real da 8.8 com 3 de 3. Avaliação da 8.9 com quatro rodadas de ajuste e uma de validação: 10 de 11 certos e nenhum conteúdo inventado ([verificacao.md](../verificacao.md)).
  - **O que ficou para outras etapas.** A ligação da resposta ao worker, a oferta com ação pendente e os casos do meio do agendamento ([P-064](../pendencias.md#p-064)) ficam para a 9, com a marcação `tem_informacao` ([P-068](../pendencias.md#p-068)), a ferramenta de convênio ([P-067](../pendencias.md#p-067)), o canal sugerido pelo modelo ([P-069](../pendencias.md#p-069)) e o atendimento automatizado claro ao paciente ([P-070](../pendencias.md#p-070)). O `tipo_preco` nos casos ([P-063](../pendencias.md#p-063)), a ficha completa ([P-065](../pendencias.md#p-065)) e o juiz por LLM ([P-066](../pendencias.md#p-066)) ficam para a 10.
