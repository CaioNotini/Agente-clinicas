```
Papel: Riscos, seção 14 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

## 14. Riscos

| Risco                                                                                  | Impacto                                | Mitigação                                                                                                                    |
| -------------------------------------------------------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Falso negativo em classificação clínica (mensagem clínica tratada como administrativa) | Alto: risco de saúde e reputacional    | Assimetria do threshold, mensagens fixas, recall medido na suíte de avaliação, auditoria                                     |
| Vazamento entre clínicas por erro de aplicação, inclusive no painel                    | Alto                                   | RLS, role de worker separada, teste de isolamento obrigatório cobrindo o painel                                              |
| Agendamento duplicado por concorrência                                                 | Médio                                  | Duas travas (`SKIP LOCKED` e `FOR UPDATE`), testes de concorrência                                                           |
| Handoff sem resposta do responsável                                                    | Alto para o paciente                   | Notificação com template, lembrete de handoff sem resposta em X minutos (a definir), handoff registrado com quem foi avisado. A urgência não depende do handoff (ADR 0009) |
| Expectativa de que o responsável converse pelo WhatsApp pessoal                        | Médio: mudança de produto              | Esclarecer antes da etapa 13 (Q-18)                                                                                          |
| Sem VPC privada no banco                                                               | Médio                                  | TLS, allowlist de IP, credencial rotacionada, RLS                                                                            |
| Credencial IAM guardada na Lightsail                                                   | Médio                                  | Permissão mínima, rotação, sem acesso administrativo                                                                         |
| Custo acima do teto                                                                    | Médio                                  | Métrica de custo por conversa, prompt caching, decisão antecipada                                                            |
| Demora na verificação da Meta                                                          | Alto para o piloto                     | Início durante a etapa 17                                                                                                    |
| Escopo crescer antes da etapa 10                                                       | Alto                                   | Ordem por dependência. Integrações externas fora do MVP                                                                      |
| Piloto sem metas definidas                                                             | Alto para a decisão de seguir ou parar | Q-15 é pré-requisito da etapa 21                                                                                             |
| Sigilo do documento e do código                                                        | Médio                                  | Publicar só o núcleo genérico. Regras e detalhes do produto ficam privados                                                   |
