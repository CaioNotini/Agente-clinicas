```
Papel: Especificação da etapa 9, function calling sobre o motor de estados.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 9: function calling sobre o motor de estados

- **Depende de:** etapas 5, 7 e 8.
- **Base:** D-11, seções [7](../arquitetura/modelo-de-dados.md#7-modelo-de-dados) e [8.1](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida) da arquitetura e as decisões 1, 3, 10, 11, 13, 14 e 24 do [guia de respostas](../guias_respostas/guia_respostas.md).
- **Objetivo:** permitir que o modelo execute ações apenas por meio das quatro ferramentas aprovadas.
- **Tarefas:**
  - 9.4 clínicas fictícias dos perfis P2, P3 e P4 da aba Perfis de clínica do guia, em [fake_clinic/](../fake_clinic/). Executada antes da 9.1, porque a pergunta de profissional e especialidade (decisão 3) e o destinatário do handoff por profissional precisam desses cenários. O [consultório solo](../fake_clinic/consultorio_solo.md) continua como tenant das regras da etapa 5.
  - 9.1 definição das ferramentas `verificar_disponibilidade`, `criar_agendamento` e `cancelar`. A `buscar_duvida_frequente` saiu com o [ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md): o conteúdo da clínica é injetado pelo código (etapa 8).
  - 9.2 ligação das ferramentas ao motor de estados.
  - 9.3 prompt reduzido nos estados `coletando_info` e `aguardando_confirmacao`.
  - 9.5 ação pendente da conversa (agendar, cancelar, remarcar ou abrir handoff), com expiração de 15 minutos. Depois disso, o agente pede a confirmação de novo. Inclui as ofertas de handoff da decisão 27 (depois da urgência, no `clinico_bloqueado`, no `ambiguo` que persiste, na pergunta administrativa sem informação e no cancelamento fora da janela com política `handoff`), com a aresta `idle -> aguardando_confirmacao` do [ADR 0003](../decisions/0003-grafo-de-transicoes.md) em `app/core/estados.py`. Uma urgência descarta a ação pendente anterior e passa a aguardar a resposta à oferta de aviso: aceite leva a `escalada`, recusa ou expiração levam a `idle`. Com `human_mode` ativo ou em `escalada`, não há oferta.
  - 9.6 confirmação do paciente antes de cancelar e de remarcar, citando data, hora e profissional.
  - 9.7 oferta de handoff na terceira repetição da mesma intenção sem solução, com a contagem feita pelo código.
  - 9.8 agrupamento de mensagens seguidas do mesmo contato (seção 8.1 da [arquitetura](../arquitetura/fluxo-mensagem.md#81-mensagem-recebida)).
- **Antes das tarefas:** os ADRs da ação pendente e do agrupamento de mensagens, [P-001](../pendencias.md#p-001) e [P-002](../pendencias.md#p-002).
- **Código:** `app/tools/`, `tests/unit/`.
- **Critério de pronto:** uma chamada fora da lista de ferramentas é rejeitada, e os fluxos de agendamento passam nos testes.
- **Fora do escopo:** novas ferramentas sem atualização desta lista.
