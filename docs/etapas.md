```
Papel: define as etapas do projeto, o que cada uma entrega, de onde vem sua base e quando é considerada concluída.
Entrada: docs/status.md
Relaciona-se com: status.md, estudo.md, arquitetura.md, principios.md, decisions/README.md, decisions/0014-configuracao-da-clinica.md, decisions/0015-conteudo-da-clinica-no-contexto.md, guias_respostas/guia_respostas.md, etapas/ (15 arquivos)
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

## Fora do escopo do MVP

A lista completa do que fica fora do MVP está na seção 10 de [arquitetura.md](./arquitetura/escopo-mvp.md#10-escopo-do-mvp). Este arquivo não repete essa lista.

## Questões em aberto

As questões Q-xx ficam em [arquitetura.md](./arquitetura/questoes.md#13-questões-em-aberto), seção 13. Cada etapa indica quais questões precisa responder, mas o texto das questões não é copiado aqui.

## Mapa

O arquivo `etapa-NN.md` de uma etapa permanece no mesmo lugar depois que ela é concluída. O `concluidas.md` guarda só as etapas 0 a 7 e não recebe etapas novas.

- [`concluidas.md`](./etapas/concluidas.md): marcos A e B, etapas 0 a 7, já concluídas. Abrir ao reverificar o critério de pronto de uma etapa fechada.
- [`etapa-08.md`](./etapas/etapa-08.md): etapa 8, conteúdo da clínica no contexto, concluída em 2026-12-02. Abrir ao planejar uma etapa que depende dela ou ao reverificar o critério de pronto.
- [`etapa-09.md`](./etapas/etapa-09.md): etapa 9, function calling sobre o motor de estados. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-10.md`](./etapas/etapa-10.md): etapa 10, suíte de avaliação. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-11.md`](./etapas/etapa-11.md): etapa 11, lembretes T-7 e T-1. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-12.md`](./etapas/etapa-12.md): etapa 12, endurecimento de concorrência e isolamento. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-13.md`](./etapas/etapa-13.md): etapa 13, handoff completo e notificação. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-14.md`](./etapas/etapa-14.md): etapa 14, painel de monitoramento. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-15.md`](./etapas/etapa-15.md): etapa 15, migração para Supabase. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-16.md`](./etapas/etapa-16.md): etapa 16, migração para Bedrock. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-17.md`](./etapas/etapa-17.md): etapa 17, WhatsAppClient. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-18.md`](./etapas/etapa-18.md): etapa 18, deploy na Lightsail. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-19.md`](./etapas/etapa-19.md): etapa 19, demo gravada. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-20.md`](./etapas/etapa-20.md): etapa 20, pré-piloto. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
- [`etapa-21.md`](./etapas/etapa-21.md): etapa 21, piloto. Abrir quando for a etapa ativa ou ao planejar uma etapa que depende dela.
