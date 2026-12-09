```
Papel: Convenção e template para registros de decisão (ADRs).
Entrada: docs/status.md
Relaciona-se com: ../estudo.md, ../arquitetura.md, ../status.md
```

# Decisões de arquitetura e documentação

Este diretório registra decisões tomadas durante a implementação que ainda não têm lugar em `estudo.md` ou `arquitetura.md`. Decisões já cobertas pelas tabelas D-xx de `arquitetura.md` não são migradas para aqui.

## Registros

A data é a do commit que criou o ADR. Revisões posteriores ficam no próprio ADR, conforme [Revisão e substituição](#revisão-e-substituição).

| ADR | Decisão | Data |
| ---- | ------- | ---------- |
| [0001](./0001-alembic.md) | Alembic na raiz do repositório | 2026-10-13 |
| [0002](./0002-contas-de-banco.md) | Contas de banco | 2026-10-19 |
| [0003](./0003-grafo-de-transicoes.md) | Grafo de transições entre estados da conversa | 2026-10-29 |
| [0004](./0004-conflito-de-horario.md) | Conflito de horário de agendamentos | 2026-11-16 |
| [0005](./0005-ordem-por-conversa.md) | Ordem de processamento por conversa | 2026-11-18 |
| [0006](./0006-provisionamento-de-roles.md) | Provisionamento das roles automatizadas | 2026-11-18 |
| [0007](./0007-fks-compostas-por-tenant.md) | FKs compostas com tenant_id | 2026-11-18 |
| [0008](./0008-conclusao-atomica-do-job.md) | Conclusão atômica do job | 2026-11-18 |
| [0009](./0009-agendamento-handoff-etapa5.md) | Agendamento e handoff da etapa 5 sem presumir recepção | 2026-11-20 |
| [0010](./0010-llmclient.md) | Contrato do LLMClient e SDK da Anthropic na versão 2026-10-21 da API | 2026-11-24 |
| [0011](./0011-lock-de-agenda-por-profissional.md) | Lock de agenda por profissional | 2026-11-25 |
| [0012](./0012-saida-da-classificacao.md) | Saída da classificação | 2026-11-26 |
| [0013](./0013-conteudo-da-auditoria.md) | Conteúdo da auditoria | 2026-12-01 |
| [0014](./0014-configuracao-da-clinica.md) | Configuração e informações administrativas da clínica | 2026-12-01 |
| [0015](./0015-conteudo-da-clinica-no-contexto.md) | Conteúdo da clínica no contexto, sem embeddings | 2026-12-01 |
| [0016](./0016-acao-pendente-da-conversa.md) | Ação pendente da conversa e ferramentas por estado | 2026-12-09 |
| [0017](./0017-agrupamento-de-mensagens.md) | Agrupamento de mensagens por conversa | 2026-12-09 |
| [0018](./0018-paciente-do-agendamento.md) | Paciente do agendamento | 2026-12-09 |

## Convenção de nomes

`NNNN-slug.md`, numeração sequencial de 4 dígitos, sem lacunas, sem reuso de número. `slug` em kebab-case, curto, descrevendo o tema (ex.: `0001-alembic.md`).

## Revisão e substituição

Um ADR aceito não é reescrito. Ele muda só destes três jeitos:

- Acrescentar "(P-NNN)" ou "(Q-NN)" ao lado de um texto, para ligar o ADR a uma pendência ou a uma questão, não conta como reescrever.
- Correção pequena, que não muda a decisão, entra na seção `## Revisões` no fim do ADR, uma linha por revisão, no formato `- AAAA-MM-DD: o que mudou ([link](...))`. O link aponta para o commit, a tarefa ou o documento que motivou a correção.
- Mudança de decisão vira ADR novo, que diz "Substitui NNNN" no Contexto. O ADR antigo passa ao status "Substituída por NNNN" e não tem o resto do texto alterado.

As seções "Revisão de AAAA-MM-DD" que já existem nos ADRs ficam como estão. A regra vale para as revisões feitas daqui em diante.

## Status possíveis

- **Proposta**: registrada, ainda não aplicada.
- **Aceita**: decidida e em vigor.
- **Substituída**: não vale mais. O registro permanece, com link para a decisão que a substituiu.

## Template

O bloco abaixo é o conteúdo completo de um ADR novo, incluindo o cabeçalho entre cercas de código.

````markdown
```
Papel: <uma linha>
Entrada: docs/status.md
Relaciona-se com: <links relativos para documentos, ADRs ou testes>
```

# NNNN: Título curto da decisão

## Contexto

O que motivou a decisão, e o trecho do documento canônico que a gerou (com link).

## Alternativas consideradas

- Alternativa A: por que foi descartada
- Alternativa B: por que foi descartada

## Decisão

O que foi decidido, em uma frase objetiva.

## Justificativa

Por que essa alternativa, em vez das outras.

## Consequências

O que passa a ser verdade, o que fica mais difícil, o que precisa ser revisitado se mudar.

## Status

Proposta | Aceita | Substituída por NNNN

## Revisões

Opcional. Uma linha por correção pequena, conforme a seção "Revisão e substituição" do [README](./README.md).
````
