# Agente Clínicas

Agente de IA que atende clínicas pelo WhatsApp: agenda, remarca e cancela consultas, envia lembretes e responde dúvidas administrativas. Começa como projeto de estudo de baixo custo e migra para o MVP atrás das mesmas interfaces.

## Contexto carregado automaticamente

Os dois arquivos abaixo já entram no contexto no início da sessão. Não abrir de novo com Read. Reler só se você mesmo os editou nesta sessão.

@docs/principios.md
@docs/status.md

Se algo nesta conversa contradizer esses documentos, eles prevalecem e a contradição deve ser relatada.

Para o resto, abrir só o que a tarefa exige. Usar os links de `docs/status.md` para ir direto ao arquivo certo. Não navegar por links em cadeia nem varrer `docs/` para "ter contexto".

Em arquivo com mais de 200 linhas, como `docs/estudo.md` e `docs/pendencias.md`, não ler o arquivo inteiro para usar uma seção. Localizar o título da seção com Grep e ler só o trecho com Read, usando offset e limit.

## Tamanho da tarefa

Classificar a tarefa antes de começar e dizer a classificação em uma linha.

- **Trivial:** uma frase de intenção e execução direta.
- **Normal:** especificação e plano em um único bloco curto. Uma aprovação.
- **Crítica:** isolamento, RLS, autorização, segurança, decisão arquitetural, alteração destrutiva ou uso da API da Anthropic. Especificação e plano aprovados separadamente.

Na dúvida entre normal e crítica, tratar como crítica.

## Fluxo de tarefa

1. **Identificar:** etapa ativa (já em `status.md`), objetivo e arquivos envolvidos.
2. **Especificar e planejar:** objetivo, escopo, fora do escopo, critérios de aceitação, arquivos afetados, riscos e testes. Aguardar aprovação conforme o tamanho da tarefa.
3. **Implementar:** a menor solução completa que atenda aos critérios, sem antecipar funcionalidades futuras.
4. **Testar:** rodar só os testes afetados, conforme a seção [Execução de testes](#execução-de-testes).
5. **Registrar pendências:** se a tarefa mudou algo que precisa ser documentado, adicionar uma linha na seção "Pendências de documentação" de `docs/status.md` dizendo o que mudou e qual documento afeta. Não editar outros documentos agora.
6. **Resumir:** o que mudou, decisões, testes executados com resultado real e o que ficou sem validação. No máximo dez linhas.

Após aprovar o plano, executar somente o que ele prevê. Qualquer ação fora do plano exige nova aprovação.

## Fechamento de etapa

Documentação e suíte completa acontecem aqui, não a cada tarefa.

1. Rodar a suíte completa conforme a skill `testes`.
2. Ler a seção "Pendências de documentação" de `docs/status.md` e atualizar cada documento canônico listado. As regras de escrita carregam automaticamente ao editar `docs/`.
3. Criar ADR em `docs/decisions/` se houve decisão arquitetural na etapa.
4. Esvaziar a seção "Pendências de documentação" e atualizar o estado da etapa em `docs/status.md`. Atualizar em `docs/status.md` o link da etapa ativa para o arquivo da próxima etapa.
5. Fazer o commit da etapa.

Se a sessão acabar antes do fechamento, as pendências continuam em `status.md` e nada se perde.

## Execução de testes

- Durante a tarefa, rodar só os testes dos arquivos afetados:
  `pytest -q --tb=short -x <arquivos ou -k nome>`
- Para repetir só o que falhou: `pytest -q --tb=short --lf`
- Nunca rodar a suíte completa fora do fechamento de etapa, salvo pedido explícito.
- Critérios de qualidade dos testes estão na skill `testes`. Carregar ao criar ou revisar testes.

## Regras de desenvolvimento

A numeração é estável porque código, testes e documentos citam as regras pelo número. As regras 18 a 21 ficam em [`.claude/rules/banco.md`](.claude/rules/banco.md) com o mesmo número. Não renumerar.

1. Respeitar a etapa ativa e seu orçamento. Não ativar serviços pagos, infraestrutura de nuvem nem avançar para o MVP sem autorização explícita.
2. Criar ou atualizar testes sempre que o comportamento mudar. Os critérios de qualidade estão na skill `testes`.
3. Não afirmar que algo funciona sem evidência de validação. Relatar o que não foi testado.
4. Regras de negócio ficam em código determinístico, nunca só no prompt. Regras de domínio ficam nos documentos canônicos e não são copiadas aqui.
5. Toda operação sobre dados pertencentes a uma clínica deve respeitar o tenant_id autorizado para aquela operação. Não confiar em um identificador de clínica fornecido pelo cliente sem validar a autorização correspondente.
6. Testar o isolamento entre clínicas, incluindo leituras, criações, atualizações, exclusões, relacionamentos e tarefas assíncronas quando aplicáveis.
7. Utilizar as interfaces aprovadas na arquitetura, como Channel, LLMClient, AgendaProvider e ReminderService, quando forem pertinentes. Não criar abstrações ou dependências indiretas sem justificativa.
8. Não criar abstrações, pastas ou arquivos para possibilidades hipotéticas. Não criar pastas vazias.
9. Mudanças de regras, decisões ou estado do projeto são registradas na seção "Pendências de documentação" de `docs/status.md` e aplicadas aos documentos canônicos no fechamento da etapa.
10. Decisões arquiteturais relevantes devem ser registradas em ADRs em `docs/decisions/`, usando o template do diretório.
11. Não resolver silenciosamente contradições ou ambiguidades que afetem requisitos, segurança ou decisões importantes. Parar e perguntar.
12. Não abrir, imprimir, copiar ou expor segredos. Não criar arquivos .env com valores reais nem versionar credenciais. Usar exclusivamente dados fictícios.
13. Seguir os procedimentos aprovados para executar testes e comandos que dependam de variáveis de ambiente, sem expor seus valores.
14. Utilizar nomes claros, curtos e consistentes para variáveis, funções e entidades relacionadas.
15. Escrever código claro e autoexplicativo. Adicionar comentários quando explicarem motivos, restrições ou comportamentos não óbvios. Não repetir em comentários o que o código já expressa claramente.
16. Commits devem ser feitos a cada etapa desenvolvida, seguindo o mesmo padrão dos commits já existentes e sem adicionar co-autor.
17. Nunca, em hipótese alguma, acessar o arquivo .env.

Regras 18 a 21: banco, roles, RLS e policies, em [`.claude/rules/banco.md`](.claude/rules/banco.md), com os mesmos números.

**Regra 22.** Testes ou ações que usem a API da Anthropic exigem aprovação do desenvolvedor na implementação e na execução. O pedido de aprovação explica o que será feito e por quê. Toda tarefa com essa regra é crítica. 23. Não tome decisões por si próprio , em caso de dúvida ou algo que deseja realizar fora do escopo, pare e pergunte.
