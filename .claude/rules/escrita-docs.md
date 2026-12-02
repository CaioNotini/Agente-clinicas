---
paths:
  - "docs/**"
  - "CLAUDE.md"
---

# Escrita dos documentos

## Estilo

- Frases simples e diretas.
- Não usar travessão nem ponto e vírgula em `docs/` e no CLAUDE.md. Código, comentários e SQL seguem a sintaxe normal.
- Links relativos para qualquer documento citado, em vez de repetir o conteúdo.
- Distinguir fatos verificados, decisões aprovadas, hipóteses, questões pendentes e funcionalidades planejadas.

## Cabeçalho obrigatório

Todo documento canônico e todo ADR começa com:

```
Papel: <uma linha>
Entrada: docs/status.md
Relaciona-se com: <links relativos>
```

## Estrutura

- Todo arquivo de `docs/` deve ser alcançável a partir de `docs/status.md` em no máximo dois cliques.
- Priorizar documentos canônicos claros, sem duplicar regras ou decisões.
- ADRs ficam em `docs/decisions/` e seguem o template do diretório.

## `docs/status.md` enxuto

Ele é carregado em toda sessão, então cada linha custa tokens em todas as conversas.

- Manter só a etapa ativa, as pendências atuais, a seção "Pendências de documentação" e os links para os documentos.
- O histórico de cada etapa fica no arquivo dela em `docs/etapas/`, não em `status.md`.

## Ao editar

- Editar só os trechos afetados. Não reescrever o documento inteiro.
- Não reler documentos que não serão alterados.
- Depois de editar `docs/` ou o CLAUDE.md, rodar `python -m scripts.verificar_docs`. A CI roda o mesmo script.
