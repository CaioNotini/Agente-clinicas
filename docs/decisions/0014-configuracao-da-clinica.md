```
Papel: define onde fica cada item de configuração da clínica e cada informação administrativa, e como esses dados chegam ao agente.
Entrada: docs/status.md
Relaciona-se com: 0015-conteudo-da-clinica-no-contexto.md, 0009-agendamento-handoff-etapa5.md, 0012-saida-da-classificacao.md, ../arquitetura.md (seções 7, 8.2 e 8.3), ../etapas.md (etapas 8, 9, 11 e 14), ../guias_respostas/guia_respostas.md, ../fake_clinic/FAQ.md, ../../app/db/models.py
```

# 0014: Configuração e informações administrativas da clínica

## Contexto

A aba Configuração da clínica da [planilha do guia](../guias_respostas/guia_respostas.md) lista 14 itens que cada clínica decide, com o lugar do dado no banco. Vários estão marcados como "a criar". Até aqui, a planilha era a fonte desses itens.

O [FAQ fictício](../fake_clinic/FAQ.md) responde dúvidas administrativas com dados que já têm coluna, como a antecedência e a janela de cancelamento em `regras_agendamento`. Guardar o mesmo dado numa coluna e num texto cria duas fontes de verdade, e o texto fica desatualizado quando a coluna muda.

O [status](../status.md) pedia este ADR antes da etapa 8, com a regra de que dado com coluna própria não entra no conteúdo de texto da clínica. O [ADR 0015](./0015-conteudo-da-clinica-no-contexto.md) tira o RAG com embeddings do MVP e põe o texto livre inteiro no contexto. Os dois se completam: este ADR decide onde fica cada dado, e o 0015 decide como o conteúdo chega ao agente.

## Alternativas consideradas

Como o dado tabular chega ao agente:

- Ficha estruturada, um texto montado pelo código a partir das tabelas. Escolhida.
- Trechos de texto gerados das colunas e reindexados a cada mudança. Descartada: duas cópias do mesmo dado e reindexação a cada mudança de preço.
- Resposta por modelo de texto, sem LLM. Descartada: não cobre perguntas combinadas nem a redação natural.

Formato da configuração:

- Colunas tipadas nas tabelas da clínica. Escolhida.
- Tabela de configuração por chave, com o valor em JSON. Descartada: perde a validação de tipo no banco e espalha a regra de leitura pelo código.

Endereço:

- Coluna `clinicas.endereco`. Escolhida.
- Texto livre. Descartada: o endereço é um valor só, usado também fora das respostas, como nos lembretes.

## Decisão

1. Dado tabular da clínica fica em tabela, com colunas tipadas. Ele chega ao agente pela ficha estruturada, montada pelo código e injetada no contexto ([ADR 0015](./0015-conteudo-da-clinica-no-contexto.md)). Dado com coluna própria não entra no texto livre de `conhecimento_clinica`.
2. Os itens da aba Configuração da clínica ficam assim:

| Item | Onde fica | Criado na | Como chega ao agente |
| --- | --- | --- | --- |
| Janela de cancelamento | `regras_agendamento.janela_cancelamento_horas` | etapa 5 | regra no código e ficha |
| Cancelamento fora da janela | `regras_agendamento.politica_cancelamento_fora_janela` | etapa 5 | regra no código e ficha |
| Antecedência mínima e máxima | `regras_agendamento.antecedencia_minima_horas` e `antecedencia_maxima_dias` | etapa 5 | regra no código e ficha |
| Agendamento fora da antecedência | coluna nova em `regras_agendamento` | antes da etapa 9 | regra no código |
| Dados de cadastro | tabela nova, com uma linha por campo pedido | etapa 9 | regra no código |
| Dado não informado | coluna de obrigatoriedade na tabela de campos de cadastro | etapa 9 | regra no código |
| Destinatário do handoff | `clinicas.telefone_plantao` e telefone por profissional ([ADR 0009](./0009-agendamento-handoff-etapa5.md)) | antes da etapa 9 | regra no código |
| Destinatário padrão do handoff | coluna nova em `clinicas` | antes da etapa 9 | regra no código |
| Atendimento de menores | coluna nova em `clinicas` | etapa 9 | regra no código e ficha |
| Convênios aceitos | tabela nova `convenios` | etapa 8 | ficha |
| Horário de funcionamento | tabela nova `horarios_funcionamento`, com faixas por dia da semana | etapa 8 | ficha |
| Tempo de espera da confirmação do lembrete | coluna nova em `clinicas` | etapa 11 | regra no código |
| Primeira consulta e retorno | `servicos.duracao_minutos` e `servicos.preco`, com o preço em `Numeric(10,2)` | etapa 2, e o tipo do preço na etapa 8 | regra no código e ficha |
| Textos das mensagens fixas | tabela nova, com uma linha por clínica e tipo de mensagem. Sem linha, vale o texto padrão de [`fixas.py`](../../app/mensagens/fixas.py) | etapa 14 | mensagem fixa, nunca gerada |

3. Fora da aba, o endereço fica em `clinicas.endereco`, criado na etapa 8. "Como chegar" e os pontos de referência ficam no texto livre. As especialidades vêm de `profissionais.especialidade`.
4. As perguntas do FAQ fictício têm esta fonte de resposta:

| Pergunta do FAQ | Fonte da resposta |
| --- | --- |
| Horário de funcionamento | `horarios_funcionamento` |
| Onde fica a clínica | `clinicas.endereco` |
| Convênios atendidos | `convenios` |
| Como cancelar | `regras_agendamento`, com a janela e a política |
| Como remarcar | texto livre |
| Chegar antes do horário | texto livre |
| Documentos para a consulta | texto livre |
| Antecedência mínima para marcar | `regras_agendamento` |
| Até quando marcar | `regras_agendamento` |
| Especialidades | `profissionais` |
| Atendimento de emergência | texto livre |
| Falta sem aviso | texto livre |
| Preço da consulta particular | `servicos.preco` |
| Reembolso do convênio | texto livre |
| Estacionamento | sem informação, para testar que o agente não inventa |

## Justificativa

- Cada dado tem uma fonte só. Uma mudança de preço vale na hora, sem reindexar e sem texto desatualizado.
- O código que aplica a regra, como a janela e a antecedência, lê a mesma coluna que a ficha mostra ao paciente. O agente não promete o que a regra recusa.
- Colunas tipadas são validadas pelo banco e seguem o padrão de `clinicas` e `regras_agendamento`.
- Cada item é criado na etapa que o usa, sem tabela antecipada e sem uso.

## Consequências

- A etapa 8 cria `horarios_funcionamento`, `convenios` e `clinicas.endereco` e passa `servicos.preco` para `Numeric(10,2)`. As tabelas novas recebem a policy `isolamento_tenant`, entram em `TABELAS_TENANT` e são cobertas pelos testes de isolamento (regra 20 do [CLAUDE.md](../../CLAUDE.md)).
- O horário de funcionamento é da clínica e informa o paciente. A disponibilidade da agenda continua vindo de `horarios_trabalho`, que é do profissional (etapa 5).
- Os itens marcados para antes da etapa 9, para a 9, para a 11 e para a 14 ficam como pendências no [status](../status.md), cada um com a etapa.
- O FAQ fictício passa a marcar a fonte de cada resposta. As perguntas respondidas pela ficha continuam como casos de teste da avaliação das dúvidas administrativas (tarefa 8.9).
- A aba Configuração da clínica da planilha passa a apontar para este ADR, que é a fonte.
- O texto próprio das mensagens fixas mantém o conteúdo mínimo obrigatório da urgência (seção 8.3 da [arquitetura](../arquitetura.md#83-escopo-clínico)) e passa pela revisão clínica da tarefa 20.5.

## Status

Aceita em 2026-12-01.
