```
Papel: Índice de entrada único da documentação, com a etapa ativa, a próxima tarefa e o mapa dos documentos.
Entrada: docs/status.md
Relaciona-se com: pendencias.md, verificacao.md, etapas.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, guias_respostas/guia_respostas.md, arquivo/README.md
```

# Status do projeto

Estado verificado em 2026-12-02. O histórico detalhado de cada mudança fica no git log e nos [ADRs](./decisions/README.md).

## Onde estamos

**Etapas 0 a 8 concluídas. A etapa 8 foi fechada em 2026-12-02. Próxima etapa: [9, function calling sobre o motor de estados](./etapas/etapa-09.md), ainda não iniciada.** A etapa 11 também já tem as dependências cumpridas ([etapas](./etapas.md)).

| Etapa  | Estado        |
| ------ | ------------- |
| 0 a 8  | concluídas    |
| 9 a 21 | não iniciadas |

O resumo do fechamento da etapa 8 está no [arquivo da etapa](./etapas/etapa-08.md). O que está verificado e o que o código garante estão em [verificacao.md](./verificacao.md).

## Próxima tarefa

A tarefa 9.4 está concluída (tenants fictícios de P2, P3 e P4 em [fake_clinic/](./fake_clinic/README.md)) e a [P-068](./pendencias.md#p-068) está implementada, com a rede de fatos_usados no código e nos testes unit e de isolamento. Falta só a reexecução da P-068 com LLM real, no fechamento (regra 22). A decisão da [P-001](./pendencias.md#p-001) está no [ADR 0016](./decisions/0016-acao-pendente-da-conversa.md). O agrupamento da [P-002](./pendencias.md#p-002) está no [ADR 0017](./decisions/0017-agrupamento-de-mensagens.md) para implementação na 9.8. O [ADR 0018](./decisions/0018-paciente-do-agendamento.md) registra a P-003, pré-requisito da P-008. O schema e a carga fictícia foram implementados. Seguem abertas as integrações de [P-004](./pendencias.md#p-004), [P-005](./pendencias.md#p-005) e [P-008](./pendencias.md#p-008). A etapa 8 também deixou para a 9 as pendências [P-064](./pendencias.md#p-064), [P-067](./pendencias.md#p-067), [P-069](./pendencias.md#p-069) e [P-070](./pendencias.md#p-070).

As pendências de cada etapa estão em [pendencias.md](./pendencias.md).

A 9.1 entregou o registry das cinco ferramentas. A 9.2 ligou ao motor apenas `verificar_disponibilidade`, aplicou o filtro da P-012 e tratou o teto de rodadas e o prazo da P-010. Passaram 368 testes afetados, em PostgreSQL descartável e com SDK simulado. P-004 e P-005 seguem para a integração da etapa 9. O aceite da oferta de encaminhamento fica na 9.5. O tratamento da última tentativa por prazo já grava a indisponibilidade ao paciente e marca o job como `dead` na mesma transação. As demais ações da P-007 seguem abertas.

A 9.3 entregou prompts por estado, instruções comuns, regras de P-069 e P-070 e versão no log de cada rodada. Passaram 101 testes de seleção e composição. A 9.4 está concluída. A 9.5 integrou estados, coleta, ação pendente, confirmação determinística de agendamento e handoff, além da suspensão de agenda pela urgência. Passaram 113 testes de schema e regressão na primeira parte e 370 testes afetados na integração, com PostgreSQL descartável e LLM simulado. A execução real fica para o fechamento, com aprovação pela regra 22. A próxima tarefa é a 9.6, que conclui os fluxos de cancelamento e remarcação.

## Pendências de documentação
- [Etapa 9](./etapas/etapa-09.md), [P-069](./pendencias.md#p-069) e [P-070](./pendencias.md#p-070): registrar a composição e o versionamento dos prompts do turno de ferramentas, as regras incluídas e o resultado da validação do comportamento no fechamento.

- Alinhar as tabelas de cadastro nas [fichas fictícias](./fake_clinic/README.md) à [P-008](./pendencias.md#p-008): nome obrigatório pelo código, nascimento e convênio configuráveis e dispensa expressa com linha opcional.
- [etapa-09.md](./etapas/etapa-09.md): corrigir no fechamento o objetivo e a tarefa 9.1 para refletir as cinco ferramentas, seus efeitos e a matriz por estado como critério de teste do registry, conforme o [ADR 0016](./decisions/0016-acao-pendente-da-conversa.md).
- [ADR 0003](./decisions/0003-grafo-de-transicoes.md): ferramentas por estado no registry e grafo da etapa 9.
- [ADR 0005](./decisions/0005-ordem-por-conversa.md): agrupamento de mensagens e conduta depois de uma mensagem morta.
- [ADR 0008](./decisions/0008-conclusao-atomica-do-job.md): agrupamento e conclusão do job sem chamada ao LLM entre o INSERT e o commit.
- [ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md): destinatário do handoff por profissional, exceção na mensagem morta e domínio de motivos com normalização da grafia de cancelamento fora da janela.
- [ADR 0010](./decisions/0010-llmclient.md) e [P-010](./pendencias.md#p-010): manter o registro da pausa do worker por 401 ou 403 e documentar a revisão da 9.2. A quarta rodada pedida produz oferta fixa sem retry. O prazo de 200 s inclui a classificação, com timeout por chamada de até 60 s limitado ao saldo e mínimo de 5 s para iniciar. Prazo esgotado gera retry e, na última tentativa, resposta de indisponibilidade e alerta da P-007.
- [ADR 0011](./decisions/0011-lock-de-agenda-por-profissional.md): nenhuma chamada ao LLM entre o INSERT e o commit da agenda.
- [ADR 0012](./decisions/0012-saida-da-classificacao.md), [guia de respostas](./guias_respostas/guia_respostas.md) e [fluxo de mensagem](./arquitetura/fluxo-mensagem.md): parser antes do LLM, adiamento de intenções, oferta de handoff por uma hora e suspensão de agenda pela urgência (decisões 11, 13 e 27). Revisar P-013: bloqueio clínico com agenda pendente reapresenta a confirmação, preserva o vencimento e não abre oferta.
- [ADR 0014](./decisions/0014-configuracao-da-clinica.md): telefone de handoff, política fora da antecedência e cadastro de menores.
- [ADR 0015](./decisions/0015-conteudo-da-clinica-no-contexto.md): fatos_usados, proibição de sugerir outro canal e atendimento automatizado no prompt.
- [guia_respostas.xlsx](./guias_respostas/guia_respostas.xlsx), aba Perfis de clínica: as clínicas de teste de P2, P3 e P4 deixaram de ser "a criar" e agora existem em [fake_clinic/](./fake_clinic/README.md) (tarefa 9.4).

## Mapa

- [`pendencias.md`](./pendencias.md): todas as pendências, por etapa, com P-NNN. Abrir ao planejar uma etapa ou ao resolver uma pendência.
- [`verificacao.md`](./verificacao.md): o que está verificado e o que o código garante. Abrir ao fechar uma etapa ou ao conferir uma garantia.
- [`etapas.md`](./etapas.md): plano de construção, etapas 0 a 21. Abrir para a especificação da etapa ativa.
- [`estudo.md`](./estudo.md): escopo, premissas e orçamento do estudo. Abrir em dúvida de escopo ou de custo.
- [`arquitetura.md`](./arquitetura.md): decisões técnicas, modelo de dados e questões em aberto. Abrir só a seção pertinente à tarefa.
- [`principios.md`](./principios.md): princípios e como são verificados.
- [`guias_respostas/guia_respostas.md`](./guias_respostas/guia_respostas.md): guia de respostas do agente, com as 26 decisões aprovadas e a planilha [`guia_respostas.xlsx`](./guias_respostas/guia_respostas.xlsx). Abrir em tarefa que muda o que o agente responde.
- [`decisions/README.md`](./decisions/README.md): ADRs 0001 a 0015. Abrir o ADR citado pela tarefa.
- [`fake_clinic/README.md`](./fake_clinic/README.md): índice dos tenants fictícios de teste, com o perfil de cada clínica (P1 a P4 e consultório solo) e a matriz do que cada uma exercita. Abrir ao escolher o tenant de um teste.
- [`arquivo/README.md`](./arquivo/README.md): registro histórico, com os diagnósticos já convertidos em P-NNN. Não abrir sem uma tarefa que cite um deles.
