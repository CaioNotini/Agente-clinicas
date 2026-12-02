```
Papel: Escopo clínico, seção 8.3 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

### 8.3 Escopo clínico

Três camadas, em ordem:

1. **Ferramentas.** O modelo só pode chamar as quatro ferramentas da seção 7. Não existe ferramenta para responder sobre saúde.
2. **Classificação com confiança.** Antes de gerar texto livre, a mensagem é classificada. Cada categoria tem um limite de confiança, mais baixo para `urgencia` e `clinico_bloqueado`, e sem intenção acima do limite a mensagem vira `ambiguo` ([ADR 0012](../decisions/0012-saida-da-classificacao.md)). A assimetria é deliberada: na dúvida, o sistema escala em vez de responder.
3. **Mensagens fixas.** `clinico_bloqueado` e `urgencia` respondem com texto aprovado previamente, nunca gerado pelo LLM, idealmente revisado por alguém com formação clínica antes do piloto.

As mensagens fixas são quatro: a de urgência, a oferta de avisar a equipe da clínica depois da urgência, a de clínico bloqueado e a de oferta de atendimento (decisões 22, 26 e 27).

**Nenhum handoff sem confirmação (decisão 27).** Nenhum handoff é aberto sem a confirmação do paciente. O agente oferece o encaminhamento e o paciente escolhe. As exceções são duas: o paciente que pede para falar com uma pessoa, cujo pedido já é a confirmação, e o erro interno `ConfiguracaoInvalida`, que é um alerta de operação e não uma transferência do paciente. A orientação de emergência da urgência não é uma oferta e sai sempre.

**Duas respostas para `clinico_bloqueado` (decisões 22 e 25).**

- Os dois casos oferecem ao paciente falar com o profissional ou seguir com o agendamento. O handoff só abre se ele aceitar (decisão 27).
- A pergunta que espera uma resposta clínica, como "posso tomar esse remédio?", recebe a mensagem fixa de clínico bloqueado, que diz que o agente não pode fornecer essa informação e faz a oferta.
- O sintoma de quem espera atendimento, como "estou com dor nas costas", recebe a oferta de atendimento, que não fala em informação negada e só oferece as duas opções.
- Sintomas odontológicos como inchaço com febre recebem a oferta de atendimento, não a mensagem de urgência, para a urgência não ser acionada em excesso. Dificuldade para respirar continua sendo urgência pela regra geral. A linha OD-02b do guia é a primeira a passar por revisão clínica, na tarefa 20.5.
- As duas respostas gravam `log_auditoria`, porque a categoria continua `clinico_bloqueado`. A classificação separa os dois casos pelo subtipo `pergunta` ou `sintoma` ([ADR 0012](../decisions/0012-saida-da-classificacao.md)).

A de `clinico_bloqueado` não cita recepção e não promete resposta imediata, porque num consultório solo pode não haver ninguém monitorando o handoff na hora. Ela termina com o texto da oferta de atendimento, e assim os dois subtipos fazem a mesma oferta. Texto padrão:

> "Não consigo responder dúvidas sobre sintomas, remédios ou tratamentos por aqui. Prefere falar com o profissional ou seguir com o agendamento?"

A de `urgencia` orienta o paciente a procurar o serviço de emergência de forma incondicional e imediata, e nunca depende do handoff nem usa o texto de handoff da clínica ([ADR 0009](../decisions/0009-agendamento-handoff-etapa5.md)). Texto padrão:

> "Se for uma emergência, ligue agora para o SAMU no 192 ou vá ao pronto-socorro mais próximo. Este canal não faz atendimento de urgência. Se você estiver passando por um momento difícil e precisar conversar, o CVV atende 24h, de graça, pelo 188."

Existe um único tipo de mensagem de urgência, sem subcategoria. Ela cobre todo risco imediato à vida, inclusive o pensamento de autolesão, e sempre traz o 192 ou o pronto-socorro de forma incondicional e o CVV (188). Uma subcategoria exigiria que o classificador acertasse também o subtipo, e um erro ali deixaria a pessoa sem o CVV. O texto padrão é escrito na tarefa 7.3 e revisado na etapa 20.

A de oferta de atendimento cita o profissional e deixa a escolha ao paciente. Texto padrão:

> "Prefere falar com o profissional ou seguir com o agendamento?"

A oferta de avisar a equipe da clínica sai depois da mensagem de urgência, em mensagem separada, e nunca oferece agendamento. Ela não faz parte do conteúdo mínimo obrigatório da urgência. O destinatário do aviso segue as decisões 5 e 12 e depende da configuração da clínica (seção 8.4). Pode ser a recepção, o profissional da consulta ou o destinatário padrão. Por isso o texto fixo não nomeia o profissional. Texto padrão:

> "Quer que eu avise a clínica sobre a sua mensagem?"

**Textos por clínica (decisão 26).** Cada clínica pode definir os textos das quatro mensagens fixas. Quando ela não define, vale o texto padrão do tipo, em [`fixas.py`](../../app/mensagens/fixas.py). Os textos próprios ficam numa tabela por clínica e tipo de mensagem, criada na etapa 14 ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)). A mensagem de urgência tem um conteúdo mínimo obrigatório que a clínica não pode remover: a orientação incondicional de ligar 192 ou procurar o pronto-socorro, e o CVV (188). O texto continua fixo e nunca é gerado pelo LLM (D-10). Quem aprova e quem revisa o texto de cada clínica é a Q-25. Hoje só existem textos padrão. Na 7.3 as mensagens fixas não têm variáveis, como o nome do paciente ou do profissional. A personalização por clínica fica para o ADR de configuração da clínica.

**Linha de corte:** se a resposta muda conforme o estado de saúde da pessoa, é fora do escopo. Se é igual para qualquer paciente, é administrativo.

**Perguntas administrativas.** Perguntas administrativas e informativas, como valor da consulta particular, reembolso, convênios aceitos, horários, endereço e documentos necessários, são da categoria `administrativo` e nunca `clinico_bloqueado`. O agente responde quando a clínica fornece a informação, na ficha estruturada das tabelas ou no texto livre dela. Quando a informação não existe, o agente não inventa resposta. Ele diz que não tem a informação e oferece ao paciente a escolha entre falar com o responsável pelo atendimento (handoff) ou seguir no atendimento automático (decisão 2). Os casos de teste estão no [FAQ](../fake_clinic/FAQ.md).

Desde a etapa 8, essa regra fica no código ([`resposta.py`](../../app/conhecimento/resposta.py)). Sem informação, o paciente recebe a mensagem fixa de [`fixas.py`](../../app/mensagens/fixas.py), nunca o texto do modelo. Na pergunta coberta em parte, ele recebe a resposta do modelo, que pode dizer de forma neutra que não tem o resto, seguida só da oferta fixa de encaminhar. A garantia depende de o modelo marcar certo se tem a informação ([P-068](../pendencias.md#p-068)).

**Conteúdo da clínica no contexto.** O dado tabular, como preço, horário, convênios, profissionais e regras, chega pela ficha estruturada, montada pelo código a partir das tabelas. O texto livre de `conhecimento_clinica` vai inteiro, filtrado por `tenant_id` e por categoria `permitido` na consulta, antes de entrar no prompt, para que um texto mal escrito pela clínica e marcado como bloqueado não vire fonte de resposta clínica. O código injeta esse bloco em toda resposta gerada pela IA, sem depender da classificação. A urgência e o `clinico_bloqueado` não recebem o bloco, porque usam mensagem fixa. O bloco usa prompt caching. Não há embeddings nem busca por similaridade no MVP. O RAG volta a ser avaliado num ADR novo se o texto permitido de uma clínica passar de 8.000 tokens, se a avaliação mostrar erro por excesso de contexto ou se o custo ou a latência pesarem ([ADR 0014](../decisions/0014-configuracao-da-clinica.md) e [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)).
