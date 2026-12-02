```
Papel: Especificação da etapa 18, deploy na Lightsail.
Entrada: docs/status.md
Relaciona-se com: ../etapas.md (índice), ../status.md
```

### Etapa 18: deploy na Lightsail

- **Depende de:** etapas 15, 16 e 17.
- **Base:** D-19, D-20 e seção 9.2 da [arquitetura](../arquitetura/ambientes-e-testes.md#92-deploy).
- **Objetivo:** colocar a aplicação em produção em uma instância única, com rollback testado.
- **Tarefas:**
  - 18.1 Dockerfile e imagem com tag do commit.
  - 18.2 script de deploy por SSH.
  - 18.3 snapshot da instância antes de cada deploy.
  - 18.4 teste de rollback para a tag anterior.
- **Critério de pronto:** a aplicação sobe na Lightsail, e o rollback foi executado e registrado.
