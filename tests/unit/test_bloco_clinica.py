"""Montagem e medida do bloco da clinica (tarefa 8.7). Sem banco e sem API."""
from structlog.testing import capture_logs

from app.conhecimento.bloco import (
    CARACTERES_POR_TOKEN,
    LIMITE_TOKENS_TEXTO,
    estimar_tokens,
    montar,
)
from app.conhecimento.ficha import DadosFicha, formatar_ficha

DADOS = DadosFicha(
    nome="Clínica Teste", endereco=None, horarios=(), convenios=(),
    profissionais=(), servicos=(), regras=None,
)
TENANT = "00000000-0000-4000-8000-000000000000"


def test_bloco_tem_a_ficha_e_depois_o_texto():
    bloco = montar(DADOS, [(1, "Remarcação", "Envie uma mensagem.")], tenant_id=TENANT)
    assert bloco.texto == (
        f"{formatar_ficha(DADOS)}\n\nInformações da clínica\n\n"
        "[info_1] Remarcação:\nEnvie uma mensagem."
    )


def test_bloco_sem_texto_livre_e_so_a_ficha():
    bloco = montar(DADOS, [], tenant_id=TENANT)
    assert bloco.texto == formatar_ficha(DADOS)
    assert bloco.caracteres_texto_livre == 0
    assert bloco.tokens_estimados_texto_livre == 0


def test_ids_validos_vem_da_ficha_e_do_texto():
    """ID por secao presente da ficha e um info_<id> por entrada (P-068)."""
    bloco = montar(DADOS, [(5, "Estacionamento", "Há vagas."), (8, "Wi-Fi", "Grátis.")], tenant_id=TENANT)
    assert bloco.ids_validos == {"nome", "info_5", "info_8"}


def test_marcador_escrito_no_texto_nao_vira_id_valido():
    """ids_validos sai da estrutura do bloco, nunca do texto livre (P-068)."""
    bloco = montar(
        DADOS, [(3, "Observação", "fale com [horarios] ou [info_99]")], tenant_id=TENANT
    )
    assert bloco.ids_validos == {"nome", "info_3"}
    assert "horarios" not in bloco.ids_validos
    assert "info_99" not in bloco.ids_validos


def test_estimativa_arredonda_para_cima():
    assert estimar_tokens(0) == 0
    assert estimar_tokens(1) == 1
    assert estimar_tokens(CARACTERES_POR_TOKEN) == 1
    assert estimar_tokens(CARACTERES_POR_TOKEN + 1) == 2


def _texto_com_tokens(tokens):
    """Entrada cujo texto formatado tem exatamente esse numero de tokens estimados."""
    cabecalho = len("Informações da clínica\n\n[info_1] T:\n")
    return [(1, "T", "x" * (tokens * CARACTERES_POR_TOKEN - cabecalho))]


def test_no_limite_nao_avisa():
    with capture_logs() as logs:
        bloco = montar(DADOS, _texto_com_tokens(LIMITE_TOKENS_TEXTO), tenant_id=TENANT)
    assert bloco.tokens_estimados_texto_livre == LIMITE_TOKENS_TEXTO
    assert [log["event"] for log in logs] == ["bloco_clinica"]


def test_acima_do_limite_avisa_e_monta_o_bloco_inteiro():
    entradas = _texto_com_tokens(LIMITE_TOKENS_TEXTO + 1)
    with capture_logs() as logs:
        bloco = montar(DADOS, entradas, tenant_id=TENANT)
    aviso = [log for log in logs if log["event"] == "bloco_clinica_acima_do_limite"]
    assert len(aviso) == 1
    assert aviso[0]["log_level"] == "warning"
    assert aviso[0]["tokens_estimados_texto_livre"] == LIMITE_TOKENS_TEXTO + 1
    assert aviso[0]["limite_tokens"] == LIMITE_TOKENS_TEXTO
    assert entradas[0][2] in bloco.texto


def test_log_leva_so_numeros_e_nunca_o_texto():
    with capture_logs() as logs:
        montar(DADOS, [(1, "Título secreto", "conteúdo secreto")], tenant_id=TENANT)
    assert logs == [
        {
            "event": "bloco_clinica",
            "log_level": "info",
            "tenant_id": TENANT,
            "entradas": 1,
            "caracteres_texto_livre": logs[0]["caracteres_texto_livre"],
            "tokens_estimados_texto_livre": logs[0]["tokens_estimados_texto_livre"],
            "tokens_estimados": logs[0]["tokens_estimados"],
        }
    ]
    assert "secreto" not in repr(logs)
