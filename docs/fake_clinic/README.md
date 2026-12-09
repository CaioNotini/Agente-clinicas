Papel: índice dos tenants fictícios de teste, com o perfil de cada um e o que cada clínica exercita.
Entrada: docs/status.md
Relaciona-se com: ../status.md, ../guias_respostas/guia_respostas.md (aba Perfis de clínica), ./clinica.md, ./clinica_dermato.md, ./clinica_ortopedia.md, ./consultorio_odontologico.md, ./consultorio_solo.md.

# Tenants fictícios de teste

Esta pasta reúne os dados fictícios usados como tenants de teste. Cada clínica cobre um perfil da aba Perfis de clínica do [guia de respostas](../guias_respostas/guia_respostas.md). Todos os dados são fictícios.

O perfil de uma clínica não é um campo no banco. Ele resulta dos dados dela, como quantas especialidades tem, quantos profissionais fazem cada serviço e quem recebe o handoff.

## Clínicas

| Clínica                                                | Perfil do guia      | Estrutura                                   |
| ------------------------------------------------------ | ------------------- | ------------------------------------------- |
| [clinica.md](./clinica.md)                             | P1                  | Várias especialidades, vários profissionais, com recepção |
| [clinica_dermato.md](./clinica_dermato.md)             | P2                  | Uma especialidade, vários profissionais, com secretaria |
| [clinica_ortopedia.md](./clinica_ortopedia.md)         | P3                  | Uma especialidade, dois profissionais, sem secretaria |
| [consultorio_odontologico.md](./consultorio_odontologico.md) | P4            | Um profissional, sem secretaria             |
| [consultorio_solo.md](./consultorio_solo.md)           | consultório solo    | Um profissional, sem recepção, tenant das regras da etapa 5 |

A clínica P1 tem dois documentos de apoio, usados como conteúdo no contexto e como casos de teste: [FAQ.md](./FAQ.md), com perguntas administrativas, e [pergs_bloqueadas.md](./pergs_bloqueadas.md), com perguntas que o agente não responde.

Urgência e clínico bloqueado são iguais nos quatro perfis, então as perguntas bloqueadas não são repetidas por clínica. Conteúdo livre de dúvidas das clínicas novas fica para quando a [P-065](../pendencias.md#p-065) ou a etapa 10 pedir.

## Matriz de cobertura

O que cada clínica exercita nas tarefas da etapa 9. As pendências citadas estão em [pendencias.md](../pendencias.md).

| O que exercita                                         | P1 clinica.md | P2 dermato | P3 ortopedia | P4 odontológico | solo |
| ------------------------------------------------------ | ------------- | ---------- | ------------ | --------------- | ---- |
| Pergunta de especialidade (decisão 3)                  | sim           | não        | não          | não             | não  |
| Pergunta de profissional (decisão 3)                   | sim           | sim        | sim          | não             | não  |
| Serviço feito por um só profissional (não pergunta)    | não           | sim        | sim          | sim             | sim  |
| Handoff para secretaria ou recepção (padrão)           | sim           | sim        | não          | não             | não  |
| Handoff por profissional (P-004)                       | não           | não        | sim          | sim             | sim  |
| Profissional sem `telefone_handoff` cai no padrão (P-004) | não        | sim (todos) | sim (Dra. Júlia) | não         | não  |
| Política fora da antecedência (P-005)                  | -             | handoff    | recusar      | agendar         | -    |
| Cancelamento fora da janela                            | handoff       | handoff    | aceitar_e_marcar | aceitar_e_marcar | aceitar_e_marcar |
| Atende menores (P-008)                                 | não definido nas fichas, default false | sim        | não          | sim             | não definido nas fichas, default false |
| Campos pedidos na tabela, em ordem (P-008) | nascimento obrigatório, convênio opcional | nascimento e convênio obrigatórios | nascimento obrigatório | nascimento obrigatório, convênio opcional | nascimento e convênio opcionais |
| `servicos.tipo_preco` diferente de fixo                | não           | não        | não          | sim (a_partir_de e sob_avaliacao) | não |

O nome é obrigatório pelo código para todos os perfis. A tabela configura somente nascimento e convênio. Uma linha opcional indica que o agente pergunta e aceita a omissão.

A Dra. Júlia, sem `telefone_handoff`, está na Ortopedia Fictícia (P3), que é uma clínica sem secretaria. É o caso principal da [P-004](../pendencias.md#p-004): numa clínica sem secretaria, o aviso de um handoff ligado a ela cai no destinatário padrão da clínica.
