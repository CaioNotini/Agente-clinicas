---
name: testes
description: Critérios de qualidade e procedimento da suíte completa. Usar ao criar, revisar ou corrigir testes e no fechamento de etapa.
---

# Testes

## Critérios de qualidade

- Cobrir os casos de falha relevantes: entradas inválidas, estados inesperados e cenários negativos.
- Em mudanças críticas (isolamento, autorização, concorrência, lembretes e classificação clínica), revisar cenários de falha e possíveis regressões antes de dar a tarefa como concluída.
- Passar nos testes não basta. Avaliar se eles detectariam uma violação real do requisito.
- Testes escritos ou revisados pelo mesmo modelo não constituem validação independente. A validação final cabe ao desenvolvedor.
- Não alegar que uma integração externa funciona em condições reais quando só testes locais ou mocks foram executados.
- Se um teste falhar, investigar a causa. Não remover, pular ou enfraquecer o teste para obter aprovação.

## Suíte completa (só no fechamento de etapa)

Delegar a um subagente para que a saída não entre na conversa principal. Instruções para o subagente:

1. Rodar `pytest -q --tb=line -p no:warnings`.
2. Se houver falhas, rodar `pytest -q --tb=short --lf` para obter os tracebacks só delas.
3. Devolver apenas: total de testes, aprovados, falhos, pulados, e para cada falha o nome do teste, o arquivo e a causa provável em uma linha.
4. Não corrigir nada. Só relatar.

A correção das falhas acontece na conversa principal, rodando apenas os testes que falharam.
