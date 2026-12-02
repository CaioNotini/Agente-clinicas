```
Papel: Handoff e painel, seção 8.4 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

### 8.4 Handoff e painel

Nenhum handoff é aberto sem a confirmação do paciente (decisão 27). Um handoff é aberto quando o paciente aceita a oferta feita depois de uma urgência, de um `clinico_bloqueado`, de um `ambiguo` que persiste após o esclarecimento, de uma pergunta administrativa sem informação na base ou de um cancelamento fora da janela com política `handoff` (seção 8.3). As exceções, abertas na hora, são o paciente que pede para falar com uma pessoa e o erro interno `ConfiguracaoInvalida`. Este último é um alerta de operação: o handoff é gravado e avisado, mas a conversa não vai para `escalada` nem para `human_mode` ([P-039](../pendencias.md#p-039)).

O responsável pelo atendimento humano é configurado pela clínica e pode ser uma recepção ou o próprio profissional. O destinatário do aviso segue estas regras (decisões 5 e 12):

- Nas clínicas sem recepção nem secretaria, o aviso vai para o profissional da consulta do paciente, ou para aquele com quem ele quer marcar.
- Sem consulta nem preferência de profissional, o aviso vai para um destinatário padrão definido previamente pela clínica.
- Nas clínicas com recepção ou secretaria, o destinatário segue a configuração da clínica.

Hoje o código ainda manda todo aviso para `clinicas.telefone_plantao` ([ADR 0009](../decisions/0009-agendamento-handoff-etapa5.md), revisão de 2026-11-26). O destinatário por profissional e o destinatário padrão entram antes da etapa 9, em [`app/handoff/abertura.py`](../../app/handoff/abertura.py).

```
Handoff aberto → grava em handoffs e muda estado_conversa para 'escalada' (na etapa 5 só grava, ver abaixo)
 ↓
Job NOTIFY_HANDOFF → envia template ao WhatsApp pessoal do responsável de plantão
 (número em clinicas.telefone_plantao. Inclui motivo e link para a conversa no painel)
 ↓
Responsável abre o painel e lê o histórico
 ↓
"Assumir conversa" → human_mode = true. O bot para de responder nesta conversa, exceto pela mensagem de urgência (seção 8.1).
 ↓
Responsável responde pelo painel → sai pelo número oficial da clínica
 ↓
"Devolver ao bot" ou encerramento → human_mode = false. Registra fim no handoff
```

Pontos que precisam ficar claros:

- **A conversa não sai do número oficial.** A conversa do paciente continua no número da Cloud API, e o responsável responde pelo painel. O WhatsApp pessoal serve só para avisar e levar ao painel. Se a intenção for que o responsável converse diretamente pelo WhatsApp pessoal, isso é outro produto, fora do MVP (Q-18).
- **Janela de 24 horas.** Se o responsável responder depois de 24 horas da última mensagem do paciente, a resposta só é aceita com template aprovado pela Meta. O painel precisa avisar isso.
- **Notificação com template.** O aviso ao WhatsApp pessoal do responsável também é um template aprovado, porque é mensagem iniciada pelo negócio.
- **Cada tentativa de handoff é registrada** em `handoffs`, incluindo o destino previsto do aviso (`notificado_para` e `notificado_canal`), quando ele foi de fato enviado (`notificado_em`), e quem assumiu.
- **Na etapa 5 o handoff só é gravado** ([`app/handoff/abertura.py`](../../app/handoff/abertura.py)). O estado da conversa e o `human_mode` não mudam, e o aviso ao responsável não é enviado. `notificado_em` fica nulo até a etapa 13. Os motivos gravados nesta etapa são `cancelamento_fora_da_janela` e `configuracao_invalida`. Detalhes no [ADR 0009](../decisions/0009-agendamento-handoff-etapa5.md).
