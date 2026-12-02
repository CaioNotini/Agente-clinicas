```
Papel: Índice de entrada único da documentação, com a etapa ativa, a próxima tarefa e o mapa dos documentos.
Entrada: docs/status.md
Relaciona-se com: pendencias.md, verificacao.md, etapas.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, guias_respostas/guia_respostas.md
```

# Status do projeto

Estado verificado em 2026-12-01. O histórico detalhado de cada mudança fica no git log e nos [ADRs](./decisions/README.md).

## Onde estamos

**Etapas 0 a 7 concluídas. A etapa 7 foi fechada em 2026-12-01. Próxima etapa: 8, conteúdo da clínica no contexto, ainda não iniciada.** O MVP não usa RAG com embeddings ([ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md)). A etapa 11 também já tem as dependências cumpridas ([etapas](./etapas.md)).

| Etapa  | Estado        |
| ------ | ------------- |
| 0 a 7  | concluídas    |
| 8 a 21 | não iniciadas |

O resumo do fechamento da etapa 7 está em [etapas.md](./etapas.md#etapa-7-classificação-mensagens-fixas-e-auditoria). O que está verificado e o que o código garante estão em [verificacao.md](./verificacao.md).

## Próxima tarefa

A etapa 8 começa pela tarefa 8.5, as tabelas dos dados administrativos do [ADR 0014](./decisions/0014-configuracao-da-clinica.md). Ela não usa serviço pago além da API da Anthropic na avaliação 8.9, que pede as duas aprovações da regra 22 do [CLAUDE.md](../CLAUDE.md).

As pendências de cada etapa estão em [pendencias.md](./pendencias.md). As que vêm antes da etapa 9 estão em [Antes da etapa 9](./pendencias.md#antes-da-etapa-9).

## Pendências de documentação

- [`estudo.md`](./estudo.md), seção 4, cita um "endpoint de chat de teste" que nenhuma etapa prevê.
- A pergunta em aberto do [ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md), sobre por que a remarcação concorrente não sofre deadlock sem o lock, vira Q-NN na fase 2 da reorganização dos docs.
- Na fase 2 da reorganização, `DONOS_ID` de `scripts/verificar_docs.py` passa a apontar para `arquitetura/questoes.md` e `arquitetura/decisoes.md`. Na fase 6, `principios.md` sai de `ISENTOS_PONTUACAO`. O script ainda não é citado nos documentos.
- O CLAUDE.md proposto para a fase 7 renumera as regras. A aprovação do uso da API da Anthropic passa da regra 22 para a 13, e a regra 22 é citada no `status.md`, nos ADRs, no código e nos testes.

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
- Diagnósticos, registro histórico: [rodada 5](./diagnosticos/2026-11-25-rodada5.md), [instabilidade da concorrência](./diagnosticos/2026-11-25-instabilidade-concorrencia.md), [rodada 4](./diagnosticos/2026-11-24-rodada4.md), [plano da rodada 3](./diagnosticos/2026-11-18-plano-rodada3.md), [rodada 2](./diagnosticos/2026-10-27-rodada2.md) e [rodada 1](./diagnosticos/2026-10-13-rodada1.md).
