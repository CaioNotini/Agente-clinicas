"""Mensagens fixas de urgencia e clinico_bloqueado, e texto de handoff (ADR 0009).

A de urgencia orienta 192 / pronto-socorro de forma incondicional e nunca usa o
texto de handoff. O texto de handoff ao paciente tem um padrao neutro, e o prazo
so aparece quando a clinica o informa. Um teste de charset barra caracteres fora
do alfabeto latino, porque um caractere cirilico parecido ja passou despercebido.
"""
import pytest

from app.mensagens import fixas
from app.mensagens.fixas import (
    DESTINO_PADRAO,
    HANDOFF_TEXTO_PACIENTE_PADRAO,
    MENSAGEM_CLINICO_BLOQUEADO,
    MENSAGEM_SEM_INFORMACAO,
    MENSAGEM_SEM_INFORMACAO_PARCIAL,
    MENSAGEM_URGENCIA,
    MENSAGENS_FIXAS,
    contem_apenas_latino,
    montar_sem_informacao,
    montar_texto_handoff_paciente,
)

# As quatro mensagens fixas da secao 8.3, em docs/arquitetura/escopo-clinico.md.
# Lidas por nome com getattr,
# para que a falta de uma constante reprove so o teste dela, e nao a coleta do arquivo.
QUATRO_FIXAS = [
    "MENSAGEM_URGENCIA",
    "MENSAGEM_OFERTA_AVISO_URGENCIA",
    "MENSAGEM_CLINICO_BLOQUEADO",
    "MENSAGEM_OFERTA_ATENDIMENTO",
]

OFERTAS = ["MENSAGEM_OFERTA_AVISO_URGENCIA", "MENSAGEM_OFERTA_ATENDIMENTO"]

# Decisao 27: nenhum handoff sem a confirmacao do paciente. Estes textos oferecem a
# escolha e nao podem prometer retorno nem encaminhamento ja feito.
PROIBIDOS = ["retorn", "responsável", "recepção", "entraremos em contato"]


def _texto(nome: str) -> str:
    return getattr(fixas, nome)


# --- charset ------------------------------------------------------------------


def test_contem_apenas_latino_aceita_portugues_acentuado():
    assert contem_apenas_latino("Olá, até às 9h. Ligue 192!")


def test_contem_apenas_latino_rejeita_cirilico():
    # "isto" com "т" e "о" cirilicos, visualmente identicos aos latinos
    assert not contem_apenas_latino("isто")


def test_mensagens_fixas_nao_tem_caractere_fora_do_alfabeto_latino():
    for nome, texto in MENSAGENS_FIXAS.items():
        assert contem_apenas_latino(texto), f"{nome} tem caractere nao latino"


def test_teste_de_charset_cobre_as_quatro_mensagens_fixas():
    # O teste acima percorre MENSAGENS_FIXAS. Uma mensagem fora do dicionario
    # escaparia dele.
    faltando = [nome for nome in QUATRO_FIXAS if nome not in MENSAGENS_FIXAS]
    assert not faltando, f"fora de MENSAGENS_FIXAS: {faltando}"


# --- sem variaveis ------------------------------------------------------------


@pytest.mark.parametrize("nome", QUATRO_FIXAS)
def test_mensagem_fixa_nao_tem_variavel(nome):
    # Na 7.3 os textos sao fixos. A personalizacao por clinica depende do ADR de
    # configuracao da clinica.
    texto = _texto(nome)
    assert "{" not in texto and "}" not in texto, f"{nome} tem variavel"


# --- urgencia -----------------------------------------------------------------


def test_urgencia_orienta_servico_de_emergencia():
    assert "192" in MENSAGEM_URGENCIA


@pytest.mark.parametrize("trecho", ["192", "188", "pronto-socorro"])
def test_urgencia_tem_o_conteudo_minimo_obrigatorio(trecho):
    # Conteudo minimo da secao 8.3: 192, pronto-socorro e CVV (188)
    assert trecho in MENSAGEM_URGENCIA.lower()


def test_urgencia_nao_depende_nem_cita_handoff():
    texto = MENSAGEM_URGENCIA.lower()
    assert "recep" not in texto
    # A urgencia nunca usa o texto de handoff ao paciente
    assert HANDOFF_TEXTO_PACIENTE_PADRAO not in MENSAGEM_URGENCIA


# --- clinico_bloqueado --------------------------------------------------------


def test_clinico_bloqueado_nao_promete_recepcao():
    assert "recep" not in MENSAGEM_CLINICO_BLOQUEADO.lower()


@pytest.mark.parametrize("nome", ["MENSAGEM_CLINICO_BLOQUEADO", *OFERTAS])
def test_texto_de_oferta_nao_promete_handoff(nome):
    texto = _texto(nome).lower()
    achados = [termo for termo in PROIBIDOS if termo in texto]
    assert not achados, f"{nome} contem {achados}"


# --- ofertas ------------------------------------------------------------------


@pytest.mark.parametrize("nome", OFERTAS)
def test_oferta_existe_e_esta_em_mensagens_fixas(nome):
    assert isinstance(_texto(nome), str) and _texto(nome).strip()
    assert MENSAGENS_FIXAS.get(nome) == _texto(nome)


# --- texto de handoff ao paciente ---------------------------------------------


def test_handoff_usa_texto_padrao_quando_clinica_nao_preenche():
    assert montar_texto_handoff_paciente(None, None) == HANDOFF_TEXTO_PACIENTE_PADRAO


def test_handoff_usa_texto_da_clinica_quando_preenchido():
    texto = "A gente te retorna em breve."
    assert montar_texto_handoff_paciente(texto, None) == texto


def test_handoff_informa_prazo_quando_a_clinica_define():
    saida = montar_texto_handoff_paciente(None, 120)
    assert "120" in saida


def test_handoff_nao_informa_prazo_quando_nulo():
    saida = montar_texto_handoff_paciente(None, None)
    assert "prazo" not in saida.lower()


# --- sem informacao (decisao 2, tarefa 8.8) -------------------------------------

OPCOES = "1 Sim, encaminhar" + chr(10) + "2 Seguir com o atendimento"


def test_sem_informacao_com_o_destino_padrao():
    assert montar_sem_informacao() == (
        "Não tenho essa informação por aqui. Quer que eu passe sua pergunta para a "
        "equipe da clínica? Ou, se preferir, podemos seguir com seu atendimento."
        + chr(10)
        + OPCOES
    )


def test_sem_informacao_parcial_fala_do_outro_topico():
    assert montar_sem_informacao(parcial=True) == (
        "Em relação ao outro tópico, não tenho essa informação por aqui. Quer que eu "
        "passe sua pergunta para a equipe da clínica? Ou, se preferir, podemos seguir "
        "com seu atendimento." + chr(10) + OPCOES
    )


@pytest.mark.parametrize("parcial", [False, True])
def test_sem_informacao_usa_o_destino_dado(parcial):
    texto = montar_sem_informacao("o Dr. Teste", parcial=parcial)
    assert "para o Dr. Teste?" in texto
    assert DESTINO_PADRAO not in texto
    assert "{" not in texto and texto.endswith(OPCOES)


@pytest.mark.parametrize("parcial", [False, True])
def test_sem_informacao_oferece_sem_prometer_handoff(parcial):
    """Decisao 27: oferece a escolha, sem dizer que ja encaminhou."""
    texto = montar_sem_informacao(parcial=parcial).lower()
    assert not [termo for termo in PROIBIDOS if termo in texto]


def test_sem_informacao_esta_no_teste_de_charset():
    assert MENSAGENS_FIXAS["MENSAGEM_SEM_INFORMACAO"] == MENSAGEM_SEM_INFORMACAO
    assert MENSAGENS_FIXAS["MENSAGEM_SEM_INFORMACAO_PARCIAL"] == MENSAGEM_SEM_INFORMACAO_PARCIAL
