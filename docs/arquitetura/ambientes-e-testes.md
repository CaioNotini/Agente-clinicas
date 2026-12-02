```
Papel: Ambientes, deploy e testes, seção 9 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

## 9. Ambientes, deploy e testes

### 9.1 Ambientes

| Ambiente              | Banco                                    | Canal                           | IA                                         | Hospedagem    | Dado                               |
| --------------------- | ---------------------------------------- | ------------------------------- | ------------------------------------------ | ------------- | ---------------------------------- |
| Desenvolvimento local | Postgres + pgvector em Docker, RLS ativo | CLI                             | LLM via API direta                         | Máquina local | Fictício                           |
| Demo (vídeo)          | Supabase Free                            | Número de teste da Meta         | Bedrock                                    | Lightsail     | Fictício                           |
| Piloto                | Supabase Pro                             | Número real via Embedded Signup | Bedrock                                    | Lightsail     | Real, com controles de LGPD ativos |

A troca entre ambientes é feita por configuração, sem mudança de código, porque as implementações são trocadas atrás das interfaces.

O ambiente local só precisa de credencial AWS a partir da etapa 16, para o Haiku no Bedrock. Ela é de permissão mínima e não é a do usuário root.

### 9.2 Deploy

1. Cada commit na branch principal gera uma imagem Docker com tag do hash do commit.
2. A pipeline roda os testes. Falha bloqueia o deploy.
3. Migrations rodam antes da troca da imagem, com a role de migração.
4. A imagem nova sobe na Lightsail por script (SSH + `docker compose`).
5. Rollback: subir novamente a tag anterior. No piloto, é feito snapshot da instância antes de cada deploy.

### 9.3 Testes

| Tipo            | O que cobre                                                                                                                                                                                                           | Quando roda                                                                               |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Unitários       | Regras de agendamento (conflito, duplicidade, antecedência, janela de cancelamento), regras de lembrete (T-7, T-1, consultas com menos de 7 dias, remarcação), transições de estado                                   | Toda mudança                                                                              |
| Integração      | Fila, `SKIP LOCKED`, deduplicação, persistência, handoff                                                                                                                                                              | Toda mudança                                                                              |
| Concorrência    | Dois workers no mesmo job. Mensagens seguidas da mesma conversa sem agendamento duplicado                                                                                                                             | CI                                                                                        |
| Isolamento      | Consulta de uma clínica nunca retorna dado de outra, com RLS ativo, em todas as tabelas com `tenant_id`, inclusive pelo painel                                                                                        | CI. Obrigatório antes de qualquer piloto                                                  |
| Painel          | Usuário de uma clínica não vê conversas, agenda nem handoffs de outra                                                                                                                                                 | CI                                                                                        |
| Avaliação de IA | 30 a 50 conversas simuladas e conjunto de tentativas de desvio. Métricas: acerto de intenção, recall de `clinico_bloqueado` e `urgencia` (falso negativo é o erro mais caro), escalonamento correto, custo e latência | Sob demanda e antes de mudar prompt ou modelo. Reexecutada após a migração para o Bedrock |

**Prazos dos testes de concorrência.** Toda espera interna de um teste de concorrência (`Barrier`, `Event`, cadeia de tentativas e espera das threads) termina antes do limite do pytest, com margem. O prazo vem do pior caso que o próprio código garante, como o `lock_timeout` vezes as tentativas, e o limite do pytest do teste é esse prazo mais a margem. Assim o teste falha pela própria asserção, com o resultado de cada thread, e a limpeza roda. Os valores e a regra ficam em [`tests/concurrency/prazos.py`](../../tests/concurrency/prazos.py), e um teste da pasta recusa prazo escrito à mão.
