```
Papel: Especificação da etapa 17, WhatsAppClient.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 17: WhatsAppClient

- **Depende de:** etapa 13.
- **Base:** D-15, seções [4](../arquitetura/componentes.md#4-stack) e [12](../arquitetura/operacao-seguranca.md#12-operação-segurança-e-lgpd) da arquitetura e as decisões 9, 15, 16 e 17 do [guia de respostas](../guias_respostas/guia_respostas.md).
- **Objetivo:** receber e enviar mensagens pela Cloud API da Meta, usando o fluxo já construído.
- **Tarefas:**
  - 17.1 envio e recebimento pela Cloud API.
  - 17.2 validação da assinatura `X-Hub-Signature-256`.
  - 17.3 submissão dos templates de lembrete e de notificação.
  - 17.4 teste com o número de teste da Meta.
  - 17.5 avaliar dedupe de mensagens por `(tenant_id, id)` (Q-19), quando o id passa a vir da Meta.
  - 17.6 transcrição de áudio. O texto transcrito segue o fluxo normal e passa pela mesma classificação que o texto, inclusive a de urgência. Whisper local no estudo e Amazon Transcribe no MVP ([P-049](../pendencias.md#p-049)). O áudio é apagado logo depois da transcrição, e a transcrição é tratada como dado de saúde. Quando a transcrição falha, o agente pede que o paciente escreva a mensagem, de preferência, ou que reenvie o áudio. O provedor é decidido em ADR antes desta tarefa.
  - 17.7 imagens enviadas pelo paciente não são guardadas.
- **Código:** `app/channels/whatsapp.py`, `tests/unit/`.
- **Critério de pronto:** uma mensagem recebida pelo webhook percorre o fluxo da etapa 3, uma assinatura inválida é rejeitada em teste, e os templates estão submetidos.
- **Atenção:** o processo de Business Verification começa nesta etapa, porque depende da fila da Meta (Q-11). No MVP, a política de opt-out do AWS Organizations precisa estar ativa antes do primeiro áudio de paciente enviado ao Amazon Transcribe.
