Papel: tenant fictício do perfil P4, um profissional só sem secretaria, para testar o caso sem pergunta de profissional, o handoff direto para o profissional e os tipos de preço a_partir_de e sob_avaliacao.
Entrada: docs/status.md
Relaciona-se com: ./README.md, ../guias_respostas/guia_respostas.md (aba Perfis de clínica), ../decisions/0014-configuracao-da-clinica.md, ../decisions/0009-agendamento-handoff-etapa5.md, ../pendencias.md (P-004, P-005, P-008).

# Consultório Odontológico Fictício: perfil P4, um profissional só

**Versão:** 1.0
**Última revisão:** dezembro de 2026
**Papel no projeto:** representar o perfil P4 do guia, um consultório de um profissional só, sem secretaria, como o de um dentista. O agente nunca pergunta especialidade nem profissional, o handoff vai direto para a profissional e as perguntas de preço de procedimento são comuns, com tipos de preço diferentes de fixo.

Este documento é dado fictício de teste. Ele traz os dados tabulares do consultório, que chegam ao agente pela ficha ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)). Conteúdo livre de dúvidas fica para quando a [P-065](../pendencias.md#p-065) ou a etapa 10 pedir.

---

## 1. Identificação

- **Nome fantasia:** Consultório Odontológico Fictício (consultório da Dra. Eva)
- **CNPJ:** 00.000.000/0005-00 (número fictício)
- **Endereço:** Rua Fictícia, 500, bairro fictício, Belo Horizonte, MG
- **Telefone de contato:** (00) 0000-0008
- **Telefone de plantão:** (00) 0000-0009 (o da própria profissional, não há recepção)
- **Fuso (`clinicas.fuso`):** America/Sao_Paulo
- **Especialidade atendida:** Odontologia

Uma só profissional e uma só especialidade, então o agente nunca pergunta especialidade nem profissional (decisão 3).

---

## 2. Quem atende

Uma profissional só, sem secretaria. A própria profissional recebe o aviso de handoff. A coluna `telefone_handoff` é prevista na [P-004](../pendencias.md#p-004) e ainda não existe no schema.

| Profissional     | Especialidade | Serviços que faz                                    | `profissionais.telefone_handoff` (P-004) |
| ---------------- | ------------- | --------------------------------------------------- | ----------------------------------------- |
| Dra. Eva Fictícia | Odontologia   | Avaliação odontológica, clareamento dental, tratamento de canal | (00) 0000-0009                 |

**Dias de atendimento:**

- **Dra. Eva Fictícia:** segunda a sexta, das 09:00 às 17:00

---

## 3. Serviços e preços

`servicos.tipo_preco` é `fixo`, `a_partir_de` ou `sob_avaliacao`. Os dois primeiros exigem preço e o último exige preço nulo ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)).

| Serviço                | `servicos.duracao_minutos` | `servicos.tipo_preco` | `servicos.preco` |
| ---------------------- | -------------------------- | --------------------- | ---------------- |
| Avaliação odontológica | 30                         | fixo                  | 180,00           |
| Clareamento dental     | 60                         | a_partir_de           | 600,00           |
| Tratamento de canal    | 60                         | sob_avaliacao         | nulo             |

---

## 4. Convênios

Convênios aceitos (`convenios`):

- Odonto Fictício Plano

Atendimento particular também disponível.

---

## 5. Regras de agendamento (colunas existentes)

| Configuração                     | Coluna                                                 | Valor            |
| -------------------------------- | ------------------------------------------------------ | ---------------- |
| Antecedência mínima para agendar | `regras_agendamento.antecedencia_minima_horas`         | 12 horas         |
| Antecedência máxima para agendar | `regras_agendamento.antecedencia_maxima_dias`          | 60 dias          |
| Janela de cancelamento           | `regras_agendamento.janela_cancelamento_horas`         | 24 horas         |
| Cancelamento fora da janela      | `regras_agendamento.politica_cancelamento_fora_janela` | aceitar_e_marcar |

Sem secretaria para resolver na hora, o cancelamento tardio é aceito e marcado, sem abrir handoff.

---

## 6. Configuração em colunas previstas (ainda não criadas)

Estes dados dependem de colunas que serão criadas nas pendências indicadas. Aqui ficam como dado fictício, com o nome da coluna prevista.

| Dado                           | Coluna prevista                                 | Pendência | Valor                               |
| ------------------------------ | ----------------------------------------------- | --------- | ----------------------------------- |
| Política fora da antecedência  | `regras_agendamento.politica_fora_antecedencia` | P-005     | agendar                             |
| Destinatário padrão do handoff | `clinicas.telefone_handoff_padrao`              | P-004     | (00) 0000-0009 (a própria profissional) |
| Atende menores                 | `clinicas.atende_menores`                       | P-008     | sim, com responsável                |

O handoff vai direto para a profissional, no `telefone_handoff` dela, que coincide com o destinatário padrão por ser a única pessoa no consultório.

**Campos de cadastro (`campos_cadastro`, P-008).** Lista fixa de campos da [P-072](../pendencias.md#p-072). Aqui o convênio é opcional.

| `nome_campo`    | `obrigatorio` | `ordem` |
| --------------- | ------------- | ------- |
| nome            | sim           | 1       |
| data_nascimento | sim           | 2       |
| convenio        | não           | 3       |

---

## 7. Atendimento de urgência

Igual aos quatro perfis. O consultório não faz atendimento de urgência nem de emergência. Em caso de emergência, o paciente deve ligar 192 ou procurar o pronto-socorro mais próximo. Sintomas odontológicos como inchaço com febre recebem a oferta de atendimento, não a mensagem de urgência (decisão 25). A mensagem fixa de urgência e a auditoria valem como nos outros perfis e o perfil nunca afrouxa esses casos.

---

## Nota final

Este documento foi gerado por inteligência artificial (IA). Todos os nomes, números, registros, endereços e dados são fictícios e não correspondem a nenhuma clínica, profissional, convênio ou pessoa real.
