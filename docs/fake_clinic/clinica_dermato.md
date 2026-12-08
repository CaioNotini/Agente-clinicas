Papel: tenant fictício do perfil P2, uma especialidade com vários profissionais e secretaria, para testar a pergunta de profissional e o handoff para a secretaria.
Entrada: docs/status.md
Relaciona-se com: ./README.md, ../guias_respostas/guia_respostas.md (aba Perfis de clínica), ../decisions/0014-configuracao-da-clinica.md, ../decisions/0009-agendamento-handoff-etapa5.md, ../pendencias.md (P-004, P-005, P-008).

# Clínica Dermato Fictícia: perfil P2, uma especialidade com secretaria

**Versão:** 1.0
**Última revisão:** dezembro de 2026
**Papel no projeto:** representar o perfil P2 do guia, uma clínica de uma só especialidade com vários profissionais e secretaria. Exercita a pergunta de profissional sem pergunta de especialidade (decisão 3) e o handoff para a secretaria como destinatário padrão (P-004).

Este documento é dado fictício de teste. Ele traz os dados tabulares da clínica, que chegam ao agente pela ficha ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)). Conteúdo livre de dúvidas fica para quando a [P-065](../pendencias.md#p-065) ou a etapa 10 pedir.

---

## 1. Identificação

- **Nome fantasia:** Clínica Dermato Fictícia
- **CNPJ:** 00.000.000/0003-00 (número fictício)
- **Endereço:** Rua Fictícia, 300, bairro fictício, Belo Horizonte, MG
- **Telefone de contato:** (00) 0000-0004
- **Telefone de plantão da secretaria:** (00) 0000-0005
- **Fuso (`clinicas.fuso`):** America/Sao_Paulo
- **Especialidade atendida:** Dermatologia

Só uma especialidade, então o agente nunca pergunta a especialidade (decisão 3).

---

## 2. Quem atende

A clínica tem três dermatologistas e uma secretaria. A coluna `telefone_handoff` é prevista na [P-004](../pendencias.md#p-004) e ainda não existe no schema. Nula significa que o aviso cai no destinatário padrão da clínica (ver seção 6).

| Profissional          | Especialidade | Serviços que faz                         | `profissionais.telefone_handoff` (P-004) |
| --------------------- | ------------- | ---------------------------------------- | ----------------------------------------- |
| Dra. Fernanda Fictícia | Dermatologia  | Consulta dermatológica, dermatoscopia digital | nulo (cai no padrão)                 |
| Dr. Gustavo Fictício   | Dermatologia  | Consulta dermatológica                   | nulo (cai no padrão)                      |
| Dra. Helena Fictícia   | Dermatologia  | Consulta dermatológica                   | nulo (cai no padrão)                      |

**Dias de atendimento por profissional:**

- **Dra. Fernanda Fictícia:** segunda e quarta, das 08:00 às 12:00
- **Dr. Gustavo Fictício:** terça e quinta, das 13:30 às 18:00
- **Dra. Helena Fictícia:** quarta e sexta, das 13:30 às 18:00

A consulta dermatológica é feita pelos três profissionais, então o agente pergunta a preferência de profissional. A dermatoscopia digital é feita só pela Dra. Fernanda, então o agente não pergunta o profissional nesse serviço (decisão 3).

---

## 3. Serviços e preços

`servicos.tipo_preco` é `fixo` quando há preço definido ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)).

| Serviço                | `servicos.duracao_minutos` | `servicos.tipo_preco` | `servicos.preco` |
| ---------------------- | -------------------------- | --------------------- | ---------------- |
| Consulta dermatológica | 30                         | fixo                  | 280,00           |
| Dermatoscopia digital  | 40                         | fixo                  | 350,00           |

---

## 4. Convênios

Convênios aceitos (`convenios`):

- Dermato Saúde Fictícia
- Plano Pele Fictício

Atendimento particular também disponível.

---

## 5. Regras de agendamento (colunas existentes)

| Configuração                              | Coluna                                               | Valor          |
| ----------------------------------------- | ---------------------------------------------------- | -------------- |
| Antecedência mínima para agendar          | `regras_agendamento.antecedencia_minima_horas`       | 3 horas        |
| Antecedência máxima para agendar          | `regras_agendamento.antecedencia_maxima_dias`        | 45 dias        |
| Janela de cancelamento                    | `regras_agendamento.janela_cancelamento_horas`       | 24 horas       |
| Cancelamento fora da janela               | `regras_agendamento.politica_cancelamento_fora_janela` | handoff      |

A secretaria existe para resolver o cancelamento tardio, então a política é `handoff`.

---

## 6. Configuração em colunas previstas (ainda não criadas)

Estes dados dependem de colunas que serão criadas nas pendências indicadas. Aqui ficam como dado fictício, com o nome da coluna prevista.

| Dado                          | Coluna prevista                                  | Pendência | Valor                         |
| ----------------------------- | ------------------------------------------------ | --------- | ----------------------------- |
| Política fora da antecedência | `regras_agendamento.politica_fora_antecedencia`  | P-005     | handoff                       |
| Destinatário padrão do handoff | `clinicas.telefone_handoff_padrao`              | P-004     | (00) 0000-0005 (secretaria)   |
| Atende menores                | `clinicas.atende_menores`                        | P-008     | sim, com responsável          |

O handoff vai para a secretaria. Como nenhum profissional tem `telefone_handoff`, todo aviso cai no destinatário padrão acima.

**Campos de cadastro (`campos_cadastro`, P-008).** Lista fixa de campos da [P-072](../pendencias.md#p-072).

| `nome_campo`     | `obrigatorio` | `ordem` |
| ---------------- | ------------- | ------- |
| nome             | sim           | 1       |
| data_nascimento  | sim           | 2       |
| convenio         | sim           | 3       |

---

## 7. Atendimento de urgência

Igual aos quatro perfis. A clínica não faz atendimento de urgência nem de emergência. Em caso de emergência, o paciente deve ligar 192 ou procurar o pronto-socorro mais próximo. A mensagem fixa de urgência e a auditoria valem como nos outros perfis e o perfil nunca afrouxa esses casos.

---

## Nota final

Este documento foi gerado por inteligência artificial (IA). Todos os nomes, números, registros, endereços e dados são fictícios e não correspondem a nenhuma clínica, profissional, convênio ou pessoa real.
