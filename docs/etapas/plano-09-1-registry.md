```
Papel: Especificação e plano propostos para a tarefa 9.1 da etapa 9.
Entrada: docs/status.md
Relaciona-se com: ./etapa-09.md, ../decisions/0016-acao-pendente-da-conversa.md, ../pendencias.md
```

# Plano da tarefa 9.1: registry de ferramentas

## Especificação para aprovação

**Classificação crítica.** O registry controla as ferramentas que o modelo pode solicitar por estado da conversa. A fonte do contrato é o [ADR 0016](../decisions/0016-acao-pendente-da-conversa.md). O código usa a sessão e o contexto autorizados da conversa. A interface usa as formas de dados existentes do [LLMClient](../../app/llm/base.py).

A entrega cobre as cinco definições de ferramenta, seus argumentos e a validação de chamadas. Inclui a matriz completa do ADR e a rejeição de qualquer argumento extra, inclusive `tenant_id`, `contato_telefone` e `mensagem_id`. O estado usado na validação vem da conversa travada. As propostas continuam sujeitas às validações de cadastro e à confirmação. A gravação da ação pendente e seu consumo pertencem à 9.5, e a ligação do registry ao processamento pertence à 9.2.

## Plano para aprovação separada

1. Conferir os contratos dos serviços de [agenda](../../app/agenda/servico.py), [cadastro](../../app/tools/agendamento.py) e [estados](../../app/core/estados.py). Detalhar os argumentos de cada ferramenta e confrontá-los com P-012, P-071 e P-072 em [pendências](../pendencias.md). Submeter ao desenvolvedor qualquer decisão de argumento ou autorização ainda em aberto.
2. Em `tests/unit/test_registry_ferramentas.py`, parametrizar as cinco colunas de ferramentas e os cinco estados do ADR 0016. Verificar a lista exposta e a aceitação ou rejeição correspondente, além de nome desconhecido, argumentos de contexto injetados, campos extras e entrada malformada. Usar chamadas locais sem acessar a API.
3. Em `app/tools/registry.py`, manter uma única matriz consultada tanto ao expor definições quanto ao validar chamadas. Reaproveitar `ChamadaFerramenta` e os estados existentes. Uma chamada rejeitada termina antes de qualquer efeito de domínio. O código de proposta existente continua responsável por rejeitar nome ou outro campo obrigatório ausente e cadastro sem configuração.
4. Rodar `pytest -q --tb=short -x tests/unit/test_registry_ferramentas.py`. Se mudar o contrato do cadastro, rodar também `tests/integration/test_carga_clinica_ficticia.py` com banco de teste. Conferir que `escalada` e `encerrada` expõem lista vazia e que chamadas rejeitadas nunca chegam à execução. Registrar o resultado em [status](../status.md).

Após a 9.1, seguir as tarefas de integração e fluxo documentadas na [etapa 9](./etapa-09.md). Na integração, testar também uma clínica sem configuração ao lado de outra configurada e um handoff com referência a profissional de outra clínica. O fechamento da etapa 9 libera a [etapa 10](./etapa-10.md), cuja sequência começa pelo conjunto fixo de conversas e tentativas de desvio, passa pelo registro de métricas e termina na comparação pontual com Sonnet. O uso da API depende das aprovações da regra 22.
