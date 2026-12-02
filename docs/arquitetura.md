```
Papel: Índice da arquitetura do MVP, com resumo, premissas, versão e o mapa dos arquivos em arquitetura/.
Entrada: docs/status.md
Relaciona-se com: estudo.md, etapas.md, decisions/0001-alembic.md, decisions/0002-contas-de-banco.md, decisions/0012-saida-da-classificacao.md, decisions/0013-conteudo-da-auditoria.md, decisions/0014-configuracao-da-clinica.md, decisions/0015-conteudo-da-clinica-no-contexto.md, status.md, guias_respostas/guia_respostas.md, arquitetura/ (12 arquivos)
```

# Arquitetura do MVP: agente de agendamento para clínicas via WhatsApp

Dezembro de 2026 · versão 2.8 · documento de referência para os sócios e para o desenvolvimento · alinhado ao plano de estudo v1.2 e às decisões do [guia de respostas](./guias_respostas/guia_respostas.md)

---

## 1. Resumo

O produto é um agente de IA que atende clínicas pelo WhatsApp. Ele agenda, remarca e cancela consultas, envia lembretes para reduzir no-show e responde dúvidas administrativas. Não faz orientação clínica.

A clínica acompanha tudo por um **painel de monitoramento**: vê a agenda, o histórico das conversas e as métricas, e assume uma conversa quando o agente encaminha o caso para o responsável pelo atendimento humano. Quando há handoff, esse responsável é avisado no WhatsApp pessoal de plantão, com link direto para a conversa no painel. O responsável é configurado pela clínica e pode ser uma recepção ou o próprio profissional, porque consultórios de um profissional só fazem parte do público-alvo ([ADR 0009](./decisions/0009-agendamento-handoff-etapa5.md)).

A arquitetura é um backend Python (FastAPI) com um worker que processa mensagens a partir de uma fila no PostgreSQL. Cada mensagem é classificada, passa por uma máquina de estados explícita com lock por conversa, e só então aciona o modelo de IA (Claude Haiku) por meio de ferramentas determinísticas. Regras de negócio ficam em código comum e testado. A IA interpreta e redige. Um único banco PostgreSQL (Supabase no MVP) atende todas as clínicas, com `tenant_id` em toda tabela e Row Level Security.

O MVP é construído a partir do **projeto de estudo**. Os módulos, interfaces, tabelas e nomes são os mesmos nos dois. A migração troca implementações atrás das interfaces e não reescreve o núcleo. O plano de estudo é a base do MVP: a mesma sequência de etapas leva do estudo ao produto.

## 2. Premissas

| Fator                       | Situação                                                                           |
| --------------------------- | ---------------------------------------------------------------------------------- |
| Time                        | 2 desenvolvedores part-time. Um deles também está cursando duas graduações         |
| Orçamento de infraestrutura | Teto de R$600/mês enquanto não houver cliente pagante                              |
| Dado tratado                | Dado de saúde, sensível pela LGPD. Estudo, testes e demo usam apenas dado fictício |
| Cronograma                  | Tratado por ordem de dependência, sem prazo fixo                                   |
| Valores comerciais          | Mensalidade e preços serão definidos depois do desenvolvimento                     |
| Metas de sucesso            | Não definidas agora. Ficam como questão em aberto (Q-15)                           |

Princípio que guia todas as decisões: **simples o bastante para uma pessoa operar, desenhado para não precisar de reescrita ao crescer para multicliente.**

## 8. Fluxos principais

As decisões numeradas citadas nas seções 8.1 a 8.4 e na seção 13 são as da lista de [decisões aprovadas do guia de respostas](./guias_respostas/guia_respostas.md#decisões-aprovadas-registradas-na-planilha).

## Mapa

- [`decisoes.md`](./arquitetura/decisoes.md): seção 3, decisões travadas D-NN. Abrir ao conferir ou citar uma decisão do desenho.
- [`componentes.md`](./arquitetura/componentes.md): seções 4 a 6, stack, componentes, credenciais, estrutura do código e interfaces. Abrir ao criar código novo ou mexer em dependência.
- [`modelo-de-dados.md`](./arquitetura/modelo-de-dados.md): seção 7, tabelas, colunas e regras do banco. Abrir em tarefa que toca o schema ou as regras de agendamento.
- [`fluxo-mensagem.md`](./arquitetura/fluxo-mensagem.md): seção 8.1, mensagem recebida, classificação, urgência e agrupamento. Abrir em tarefa do processamento da mensagem.
- [`lembretes.md`](./arquitetura/lembretes.md): seção 8.2. Abrir em tarefa de lembretes.
- [`escopo-clinico.md`](./arquitetura/escopo-clinico.md): seção 8.3, o que o agente não responde e as mensagens fixas. Abrir em tarefa de classificação ou resposta clínica.
- [`handoff.md`](./arquitetura/handoff.md): seção 8.4, handoff e painel. Abrir em tarefa de handoff ou do painel.
- [`ambientes-e-testes.md`](./arquitetura/ambientes-e-testes.md): seção 9, ambientes, deploy e testes. Abrir em tarefa de infraestrutura ou da estratégia de testes.
- [`escopo-mvp.md`](./arquitetura/escopo-mvp.md): seções 10 e 11, escopo do MVP e plano de construção. Abrir em dúvida de escopo.
- [`operacao-seguranca.md`](./arquitetura/operacao-seguranca.md): seção 12, operação, segurança e LGPD. Abrir em tarefa de segurança, LGPD ou operação.
- [`questoes.md`](./arquitetura/questoes.md): seção 13, questões em aberto Q-NN. Abrir ao decidir ou citar uma questão.
- [`riscos.md`](./arquitetura/riscos.md): seção 14, riscos. Abrir ao avaliar um risco novo.
