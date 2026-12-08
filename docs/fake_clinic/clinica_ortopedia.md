Papel: tenant fictício do perfil P3, uma especialidade com dois profissionais e sem secretaria, para testar o handoff por profissional com um profissional sem telefone de handoff.
Entrada: docs/status.md
Relaciona-se com: ./README.md, ../guias_respostas/guia_respostas.md (aba Perfis de clínica), ../decisions/0014-configuracao-da-clinica.md, ../decisions/0009-agendamento-handoff-etapa5.md, ../pendencias.md (P-004, P-005, P-008).

# Ortopedia Fictícia: perfil P3, dois profissionais sem secretaria

**Versão:** 1.0
**Última revisão:** dezembro de 2026
**Papel no projeto:** representar o perfil P3 do guia, uma clínica sem secretaria em que o handoff vai para o profissional da consulta ou para aquele com quem o paciente quer marcar. A Dra. Júlia fica sem `telefone_handoff` de propósito, para exercitar a queda no destinatário padrão (P-004) numa clínica sem secretaria.

Este documento é dado fictício de teste. Ele traz os dados tabulares da clínica, que chegam ao agente pela ficha ([ADR 0015](../decisions/0015-conteudo-da-clinica-no-contexto.md)). Conteúdo livre de dúvidas fica para quando a [P-065](../pendencias.md#p-065) ou a etapa 10 pedir.

---

## 1. Identificação

- **Nome fantasia:** Ortopedia Fictícia
- **CNPJ:** 00.000.000/0004-00 (número fictício)
- **Endereço:** Avenida Fictícia, 400, bairro fictício, Belo Horizonte, MG
- **Telefone de contato:** (00) 0000-0006
- **Telefone de plantão:** (00) 0000-0006 (não há recepção nem secretaria)
- **Fuso (`clinicas.fuso`):** America/Sao_Paulo
- **Especialidade atendida:** Ortopedia

Só uma especialidade, então o agente nunca pergunta a especialidade (decisão 3).

---

## 2. Quem atende

Dois ortopedistas, sem secretaria. O próprio profissional recebe o aviso de handoff. A coluna `telefone_handoff` é prevista na [P-004](../pendencias.md#p-004) e ainda não existe no schema. Nula significa que o aviso cai no destinatário padrão da clínica (ver seção 6).

| Profissional        | Especialidade | Serviços que faz                       | `profissionais.telefone_handoff` (P-004) |
| ------------------- | ------------- | -------------------------------------- | ----------------------------------------- |
| Dr. Igor Fictício   | Ortopedia     | Consulta ortopédica, infiltração articular | (00) 0000-0007                       |
| Dra. Júlia Fictícia | Ortopedia     | Consulta ortopédica                    | nulo (cai no padrão)                      |

**Dias de atendimento por profissional:**

- **Dr. Igor Fictício:** segunda e quarta, das 08:00 às 12:00
- **Dra. Júlia Fictícia:** terça e quinta, das 08:00 às 12:00

A consulta ortopédica é feita pelos dois profissionais, então o agente pergunta a preferência de profissional. A infiltração articular é feita só pelo Dr. Igor, então o agente não pergunta o profissional nesse serviço (decisão 3).

A Dra. Júlia não tem `telefone_handoff`, então o aviso de um handoff ligado a ela cai no destinatário padrão da clínica (seção 6).

---

## 3. Serviços e preços

`servicos.tipo_preco` é `fixo` quando há preço definido ([ADR 0014](../decisions/0014-configuracao-da-clinica.md)).

| Serviço               | `servicos.duracao_minutos` | `servicos.tipo_preco` | `servicos.preco` |
| --------------------- | -------------------------- | --------------------- | ---------------- |
| Consulta ortopédica   | 40                         | fixo                  | 320,00           |
| Infiltração articular | 30                         | fixo                  | 500,00           |

---

## 4. Convênios

A clínica não atende convênios. Apenas atendimento particular. A tabela `convenios` fica vazia para este tenant.

---

## 5. Regras de agendamento (colunas existentes)

| Configuração                     | Coluna                                                 | Valor            |
| -------------------------------- | ------------------------------------------------------ | ---------------- |
| Antecedência mínima para agendar | `regras_agendamento.antecedencia_minima_horas`         | 24 horas         |
| Antecedência máxima para agendar | `regras_agendamento.antecedencia_maxima_dias`          | 30 dias          |
| Janela de cancelamento           | `regras_agendamento.janela_cancelamento_horas`         | 48 horas         |
| Cancelamento fora da janela      | `regras_agendamento.politica_cancelamento_fora_janela` | aceitar_e_marcar |

Sem secretaria para resolver na hora, o cancelamento tardio é aceito e marcado, sem abrir handoff.

---

## 6. Configuração em colunas previstas (ainda não criadas)

Estes dados dependem de colunas que serão criadas nas pendências indicadas. Aqui ficam como dado fictício, com o nome da coluna prevista.

| Dado                           | Coluna prevista                                 | Pendência | Valor                              |
| ------------------------------ | ----------------------------------------------- | --------- | ---------------------------------- |
| Política fora da antecedência  | `regras_agendamento.politica_fora_antecedencia` | P-005     | recusar                            |
| Destinatário padrão do handoff | `clinicas.telefone_handoff_padrao`              | P-004     | (00) 0000-0006 (telefone de plantão) |
| Atende menores                 | `clinicas.atende_menores`                       | P-008     | não atende                         |

O handoff vai para o profissional da consulta ou para aquele com quem o paciente quer marcar. O Dr. Igor recebe no próprio `telefone_handoff`. A Dra. Júlia não tem telefone, então o aviso cai no destinatário padrão acima.

**Campos de cadastro (`campos_cadastro`, P-008).** Lista fixa de campos da [P-072](../pendencias.md#p-072). Esta clínica não pede convênio, por ser só particular.

| `nome_campo`    | `obrigatorio` | `ordem` |
| --------------- | ------------- | ------- |
| nome            | sim           | 1       |
| data_nascimento | sim           | 2       |

---

## 7. Atendimento de urgência

Igual aos quatro perfis. A clínica não faz atendimento de urgência nem de emergência. Em caso de emergência, o paciente deve ligar 192 ou procurar o pronto-socorro mais próximo. A mensagem fixa de urgência e a auditoria valem como nos outros perfis e o perfil nunca afrouxa esses casos.

---

## Nota final

Este documento foi gerado por inteligência artificial (IA). Todos os nomes, números, registros, endereços e dados são fictícios e não correspondem a nenhuma clínica, profissional, convênio ou pessoa real.
