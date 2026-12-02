```
Papel: Operação, segurança e LGPD, seção 12 da arquitetura.
Entrada: docs/status.md
Relaciona-se com: ../arquitetura.md (índice), ../status.md
```

## 12. Operação, segurança e LGPD

**Fundação técnica (agora).** Criptografia em trânsito e em repouso, isolamento por tenant com RLS, minimização de dado (sem prontuário), log de auditoria, controle de acesso, retenção zero na IA, segredos fora do código.

**Formalização (com o piloto real).** Contrato de tratamento de dados com cada clínica, com a lista de subprocessadores (Meta, AWS e Supabase). Política de privacidade. Encarregado de dados. Fluxo formal de consentimento, que preenche a tabela `consents`. Procedimento para pedidos de privacidade, que usa `privacy_requests`.

**Credenciais.** Tokens da Meta ficam no Secrets Manager, por clínica, obtidos pelo fluxo oficial de autorização. Existe um processo mínimo de reconexão para quando um token expirar ou for revogado. A credencial IAM da aplicação tem permissão mínima e é rotacionada, porque a Lightsail não assume roles IAM.

**Acesso ao painel.** Cada usuário pertence a uma clínica e só enxerga os dados dela. O acesso é protegido por login, e o papel do usuário define o que ele pode fazer (por exemplo, ver ou também assumir conversas).

**Conta e titularidade.** A conta AWS é dedicada ao projeto, com um e-mail operacional, não pessoal, controlado pelos dois sócios. O mesmo endereço é usado no Business Manager da Meta, no Supabase e na Lightsail. O usuário root tem MFA e não é usado no dia a dia. Alertas de cobrança (AWS Budgets) vão para esse endereço. Um CNPJ não é necessário para desenvolvimento e demo, mas passa a ser necessário antes do piloto pago (Q-14).

**Backup.** Plano Pro do Supabase, com backup diário e retenção de 7 dias. A restauração é testada antes do piloto.

**Multicliente.** Cada clínica tem o próprio número de WhatsApp, sob o mesmo Business Manager na Meta. Um único webhook atende todas as clínicas, identificando a clínica pelo `phone_number_id`. A clínica é dona do número e do histórico. O time é operador autorizado.

**Monitoramento.** Métricas da Lightsail para infraestrutura. Log estruturado para produto: taxa de confirmação de lembrete, taxa de agendamento concluído pelo agente, taxa de handoff, latência média e custo médio por conversa. Essas métricas aparecem no painel da clínica.
