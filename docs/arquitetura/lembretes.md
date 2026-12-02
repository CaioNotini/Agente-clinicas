```
Papel: Fluxo dos lembretes, seção 8.2 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

### 8.2 Lembretes

Regra de antecedência, aplicada quando o agendamento é confirmado:

| Momento              | Quando se aplica                                                    | Conteúdo                                     | Ação esperada do paciente       |
| -------------------- | ------------------------------------------------------------------- | -------------------------------------------- | ------------------------------- |
| T-7 dias             | Consulta marcada com 7 dias ou mais de antecedência                 | Pede confirmação e oferece remarcação        | Confirmar, remarcar ou cancelar |
| T-1 dia              | Consulta marcada com mais de 1 dia de antecedência (com ou sem T-7) | Confirmação curta                            | Confirmar, remarcar ou cancelar |
| Confirmação imediata | Consulta marcada com menos de 1 dia de antecedência                 | Confirma o horário no momento do agendamento | Não há lembrete futuro          |

Fluxo:

```
Agendamento confirmado → aplica a regra de antecedência e cria registros em lembretes

[varredura, a cada 15 min, role worker_jobs]
 ↓
ReminderService.buscar_pendentes() → lembretes com enviar_em <= agora e status 'pendente'
 ↓
Para cada um: cria job SEND_REMINDER (run_at = agora) e marca como 'enfileirado'
 ↓
[worker] ReminderService.send_reminder(...) → Channel.send_template(...)
 ↓
Resposta do paciente → classificação restrita (confirmar / cancelar / remarcar / dúvida)
 ↓
Sem resposta ao T-7 → nenhum lembrete adicional. O próximo passo é o T-1
Sem resposta ao T-1 até o fim do tempo de espera → segundo envio do T-1 (decisão 18)
Sem resposta ao segundo envio → nenhum lembrete novo e nenhum handoff
```

Regras complementares:

- **Sem resposta (decisão 18).** Só o último lembrete enviado, o T-1, ganha um segundo envio, depois do tempo de espera da confirmação. Uma consulta recebe no máximo 3 mensagens: T-7, T-1 e o segundo envio do T-1. Isso substitui a regra anterior, que abria handoff quando não havia resposta ao T-1. O tempo de espera é configurado pela clínica, numa coluna de `clinicas` criada na etapa 11 ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)).

- **Consultas marcadas entre 1 e 7 dias de antecedência** recebem só o T-1, porque o T-7 já passou no momento do agendamento.
- **Remarcação:** os lembretes pendentes da consulta anterior são cancelados, e a regra é aplicada de novo à nova data.
- **Cancelamento pelo paciente:** cancela os lembretes pendentes.
- **Janela de cancelamento:** para o T-1 permitir reaproveitar a vaga, a janela de cancelamento de cada clínica precisa ser maior que 1 dia (Q-13).
- **Testes:** cada regra tem teste unitário, incluindo os casos de borda (7 dias exatos, 1 dia exato e menos de 1 dia).

O envio concorrente com `asyncio.gather` resolve o gargalo de volume. Celery entra só quando o envio ficar lento o bastante para não caber no ciclo de 15 minutos.
