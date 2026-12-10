```
Papel: Distingue o paciente do contato que escreve para a clínica.
Entrada: docs/status.md
Relaciona-se com: ../pendencias.md, ./0016-acao-pendente-da-conversa.md
```

# 0018: Paciente do agendamento

## Contexto

Na [P-003](../pendencias.md#p-003), um contato pode agendar para outra pessoa, inclusive como responsável por um menor.

## Alternativas consideradas

Identificar o paciente pelo telefone atribuiria ao contato as consultas de terceiros. Uma tabela de pacientes exigiria identificar e manter um cadastro permanente além do necessário para a consulta.

## Decisão

O código exige o nome do paciente em toda proposta de agendamento. A ferramenta `registrar_dados_paciente` aceita nome, nascimento e convênio ([P-072](../pendencias.md#p-072)). O nome fica fora da tabela. Zero linhas bloqueiam a proposta e qualquer linha configura o cadastro. P1 e solo usam nascimento na ordem 1 e convênio na ordem 2. Somente `data_nascimento` e `convenio` são configuráveis por clínica. Cada linha de `campos_cadastro` indica um campo que o agente pede. Com `obrigatorio = false`, o paciente pode omitir a resposta e a proposta pode prosseguir. O código pede primeiro o nome. A ordem da tabela se aplica somente aos dois campos configuráveis. A migration cria apenas o schema. A configuração fictícia de P1 cabe ao carregador idempotente e a do consultório solo à fixture do cenário.

O telefone identifica o contato da conversa. A confirmação copia o nome para `paciente_nome`, a data de nascimento, quando coletada, para `paciente_nascimento` e o nome do convênio, quando coletado, para `paciente_convenio`. O código resolve o convênio com base no cadastro do tenant e grava o nome autorizado na confirmação, conforme a [P-072](../pendencias.md#p-072). Registros anteriores podem ter esses campos nulos.

## Justificativa

Um responsável pode marcar consultas para pacientes diferentes pelo mesmo telefone. Guardar os dados por agendamento preserva a identidade da pessoa atendida em cada consulta.

## Consequências

A configuração de cadastro e de atendimento a menores da [P-008](../pendencias.md#p-008) orienta a coleta. P1 e solo usam o default `atende_menores = false` porque suas fichas não definem a política. Essa coluna terá efeito no fluxo de `coletando_info`. Quando a data de nascimento é opcional e o paciente a omite, a idade fica desconhecida. A ausência da data não permite presumir maioridade. Se a conversa identificar um menor, aplica-se a política da clínica e, quando houver atendimento, o agente avisa que o responsável deve acompanhar o paciente, conforme a [decisão 8](../guias_respostas/guia_respostas.md). Para fins de privacidade, uma solicitação de acesso ou exclusão exige distinguir os dados do paciente dos dados do contato. O telefone compartilhado, sozinho, não comprova a identidade do paciente nem os poderes do responsável.

## Status

Aceita
