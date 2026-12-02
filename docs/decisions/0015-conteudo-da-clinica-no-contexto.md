```
Papel: decide como o conteúdo de cada clínica chega ao agente no MVP, com o dado tabular pela ficha e o texto livre inteiro no contexto, sem embeddings.
Entrada: docs/status.md
Relaciona-se com: 0014-configuracao-da-clinica.md, 0010-llmclient.md, 0012-saida-da-classificacao.md, ../arquitetura/decisoes.md (D-02, D-11 e D-14), ../arquitetura/componentes.md, ../arquitetura/modelo-de-dados.md, ../arquitetura/fluxo-mensagem.md, ../arquitetura/escopo-clinico.md, ../arquitetura/questoes.md (Q-01), ../etapas.md (etapas 8, 9 e 16), ../estudo.md, ../fake_clinic/FAQ.md, ../../migrations/versions/a0ed7e989e57_habilita_extensao_vector.py
```

# 0015: Conteúdo da clínica no contexto, sem embeddings

## Contexto

A D-14 da [arquitetura](../arquitetura/decisoes.md#3-decisões) previa RAG com o Cohere Embed Multilingual v3 via Bedrock, e a etapa 8 previa o cliente de embeddings, a divisão em trechos e a busca por similaridade. A Q-01 pedia validar a região, o preço, a retenção zero e a taxa de recuperação.

O conteúdo de uma clínica é pequeno. Pelo [ADR 0014](./0014-configuracao-da-clinica.md), o dado tabular, como preço, horário, convênios, profissionais e regras, sai do texto livre. No FAQ fictício sobram 6 entradas de texto livre.

A etapa 7 mostrou que a qualidade se mede bem com casos de avaliação, a custo de centavos (avaliação da classificação no [status](../status.md)). O RAG exigiria conta AWS, credencial IAM no ambiente local, validação de retenção zero para embeddings e reindexação, com ganho só para textos grandes.

## Alternativas consideradas

- RAG com o Cohere via Bedrock, a D-14 anterior. Descartada para o MVP: mais um serviço pago, credencial AWS no ambiente local, as validações da Q-01 e o risco de a busca não trazer o trecho certo, sem ganho para um texto deste tamanho.
- RAG com modelo de embedding local, como o Ollama. Descartada: o modelo não existe no Bedrock, o que obrigaria reindexar na migração, e acrescenta um serviço para operar.
- Todo o conteúdo no contexto, inclusive o dado tabular como texto. Descartada para o dado tabular, por criar duas fontes de verdade ([ADR 0014](./0014-configuracao-da-clinica.md)). Escolhida para o texto livre.
- Ferramenta que busca o conteúdo sob demanda (`buscar_duvida_frequente`). Descartada: depende de o modelo decidir chamar a ferramenta, acrescenta uma chamada e deixa espaço para resposta inventada quando ele não chama.

## Decisão

1. O MVP não usa embeddings nem busca por similaridade. Embeddings e o Bedrock para embeddings saem do MVP.
2. O dado tabular da clínica fica em tabelas e chega ao agente pela ficha estruturada do [ADR 0014](./0014-configuracao-da-clinica.md).
3. O texto livre fica em `conhecimento_clinica`, com uma linha por entrada, `tenant_id` e `categoria` (`permitido` ou `bloqueado`). Ele vai inteiro no contexto, filtrado por `tenant_id` e por categoria `permitido` na própria consulta, antes de entrar no prompt.
4. O código injeta o bloco da clínica, com a ficha e o texto permitido, em toda chamada em que a IA gera uma resposta, sem depender da classificação. Assim, "e qual o endereço?" no meio de um agendamento e "tem horário sábado?" classificado como `agendamento` são respondidos com o conteúdo da clínica. A urgência e o `clinico_bloqueado` não recebem o bloco, porque usam mensagem fixa. A classificação também não recebe, porque só rotula a mensagem ([ADR 0012](./0012-saida-da-classificacao.md)).
5. O bloco injetado usa prompt caching, porque é igual em todas as respostas da mesma clínica enquanto o conteúdo não muda.
6. A ferramenta `buscar_duvida_frequente` sai da lista. Ficam 3 ferramentas: `verificar_disponibilidade`, `criar_agendamento` e `cancelar` (D-11).
7. A qualidade das respostas é garantida por avaliação com casos (tarefa 8.9), e não pela busca.

**Gatilho de reavaliação.** Um ADR novo decide se o RAG volta, e com qual modelo de embedding, quando ocorrer qualquer um destes casos:

- O texto permitido de uma clínica passar de 8.000 tokens. O tamanho é medido pelos tokens de entrada reais da avaliação e estimado na gravação pelo tamanho do texto, cerca de 16.000 caracteres (Revisões, 2026-12-02).
- A avaliação mostrar respostas erradas por excesso de contexto.
- O custo ou a latência do bloco injetado se tornarem relevantes na avaliação ou na operação.

## Justificativa

- Com o texto inteiro no contexto, a resposta não depende de a busca acertar o trecho.
- 8.000 tokens cabem mais de 10 vezes o texto livre do FAQ fictício, o bastante para 50 a 80 entradas. No `claude-haiku-5-5`, a US$ 0,10 por milhão de tokens de entrada, 8.000 tokens custam US$ 0,0008 por resposta, e menos com o cache.
- A injeção pelo código é determinística. O modelo sempre vê o conteúdo e não precisa decidir buscar.
- O filtro por categoria na consulta mantém a barreira que o RAG teria. O texto bloqueado nunca chega ao prompt.

## Consequências

- `conhecimento_clinica` tem uma linha por entrada, com título, conteúdo e categoria. Cada linha corresponde a um trecho se o RAG voltar. Uma coluna `embedding`, com o modelo usado, pode entrar por migration sem reestruturar a tabela.
- A extensão `vector` continua instalada e sem uso (D-02). A imagem `pgvector/pgvector:pg15` e a migration `a0ed7e989e57` ficam como estão. O comentário da migration, que cita o RAG na etapa 8, ficou desatualizado e não é editado, porque a migration já foi aplicada. Se uma coluna `vector` entrar, o downgrade da extensão precisa ser revisto, porque a coluna impede o `DROP EXTENSION`.
- O texto da clínica é tratado como dado, nunca como instrução, como o texto do paciente. Se for enviado como bloco `document`, vai numa mensagem `user` ([ADR 0010](./0010-llmclient.md)).
- O cache vale por prefixo. O bloco da clínica precisa ficar numa posição estável do prompt, antes da conversa, com o marcador de cache depois dele. O tamanho mínimo que entra no cache depende do modelo, e no `claude-haiku-5-5` a referência é de 512 tokens, a conferir na documentação na implementação. Um bloco menor que o mínimo funciona igual, só não usa o cache. A posição exata no prompt é decidida na tarefa 8.8.
- O tamanho do bloco é medido a cada montagem (tarefa 8.7), com aviso acima do limite do gatilho.
- A interface `EmbeddingClient` sai da lista de interfaces aprovadas.
- A etapa 8 é redefinida em [etapas.md](../etapas.md), com as tarefas 8.1 a 8.4 removidas e as novas 8.5 a 8.9. A tarefa 9.1 passa a definir 3 ferramentas. A tarefa 16.2, de retenção zero para embeddings, é removida. A Q-01 é encerrada.
- O Bedrock para o LLM no MVP (D-13 e etapa 16) não muda.

## Status

Aceita em 2026-12-01. Revista em 2026-12-02 (linhas em Revisões).

## Revisões

- 2026-12-02: no teste real da tarefa 8.8, o prefixo do prompt (instruções e bloco da clínica, 3.785 caracteres) deu 1.955 tokens no `claude-haiku-5-5`, cerca de 1,9 caractere por token em português. A estimativa do bloco passou de 3 para 2 caracteres por token, e o limite de 8.000 tokens corresponde a cerca de 16.000 caracteres, e não 24.000. A posição no prompt foi decidida na 8.8: o bloco vai numa primeira mensagem `user`, com o marcador de cache, antes da mensagem do paciente ([revisão de 2026-12-02 do ADR 0010](./0010-llmclient.md)). O bloco da clínica fictícia passou do mínimo do cache, foi gravado na primeira chamada e lido nas seguintes.
- 2026-12-02: avaliação da tarefa 8.9 ([relatório da validação](../../eval/resultados/respostas_2026-12-02_1916.md)): 10 de 11 casos certos na validação, sem conteúdo inventado. A falha foi uma marcação errada de `tem_informacao` com texto honesto ([P-068](../pendencias.md#p-068)). Nenhum caso mostrou resposta errada por excesso de contexto, e o custo ficou abaixo de US$ 0,002 por rodada de 19 casos. O gatilho de reavaliação não foi atingido.
