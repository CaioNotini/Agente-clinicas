"""Carga da clinica ficticia e restricoes de conhecimento_clinica (tarefa 8.6).

A carga roda num tenant aleatorio, nunca no TENANT_FICTICIO, para o teste nao
apagar a clinica carregada no banco local. O passo 1 usa a conta de administracao,
como o script. O passo 2 e todas as conferencias usam a app_clinicas (regra 19).
"""
import re
import uuid
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.config import DATABASE_URL, MIGRATION_DATABASE_URL
from app.tools.agendamento import propor_agendamento
from app.mensagens.fixas import CADASTRO_NAO_CONFIGURADO
from structlog.testing import capture_logs
from scripts import carregar_clinica_ficticia as carga

engine_app = create_engine(DATABASE_URL)
engine_admin = create_engine(MIGRATION_DATABASE_URL)

TABELAS = (
    "campos_cadastro",
    "conhecimento_clinica",
    "servicos",
    "profissionais",
    "convenios",
    "horarios_funcionamento",
    "regras_agendamento",
    "clinicas",
)


def _carregar(tenant):
    with engine_admin.begin() as conexao:
        carga.criar_clinica(conexao, tenant)
    with engine_app.begin() as conexao:
        carga.carregar_dados(conexao, tenant)


def _apagar(*tenants):
    with engine_admin.begin() as conexao:
        for tabela in TABELAS:
            for tenant in tenants:
                conexao.execute(text(f"DELETE FROM {tabela} WHERE tenant_id = :t"), {"t": str(tenant)})


@pytest.fixture
def tenant():
    tenant = uuid.uuid4()
    yield tenant
    _apagar(tenant)


@contextmanager
def _sessao(tenant):
    with engine_app.begin() as conexao:
        conexao.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
        yield conexao


def _contagens(tenant):
    with _sessao(tenant) as conexao:
        return {
            tabela: conexao.execute(text(f"SELECT count(*) FROM {tabela}")).scalar()
            for tabela in TABELAS
        }


ESPERADO = {
    "campos_cadastro": 2,
    "conhecimento_clinica": 7,
    "servicos": 3,
    "profissionais": 4,
    "convenios": 3,
    "horarios_funcionamento": 11,
    "regras_agendamento": 1,
    "clinicas": 1,
}


def test_carga_cria_os_dados_da_clinica(tenant):
    _carregar(tenant)
    assert _contagens(tenant) == ESPERADO
    with _sessao(tenant) as conexao:
        assert conexao.execute(text(
            "SELECT nome_campo, obrigatorio, ordem FROM campos_cadastro ORDER BY ordem"
        )).all() == [("data_nascimento", True, 1), ("convenio", False, 2)]
        clinica = conexao.execute(
            text("SELECT nome, endereco, telefone_plantao FROM clinicas")
        ).one()
        regras = conexao.execute(
            text(
                "SELECT antecedencia_minima_horas, antecedencia_maxima_dias, "
                "janela_cancelamento_horas, politica_cancelamento_fora_janela FROM regras_agendamento"
            )
        ).one()
        precos = conexao.execute(text("SELECT DISTINCT preco::text, tipo_preco FROM servicos")).all()
    assert clinica == (carga.NOME, carga.CLINICA["endereco"], carga.CLINICA["telefone_plantao"])
    assert regras == (2, 60, 48, "handoff")
    assert precos == [("250.00", "fixo")]


def test_carga_rodada_duas_vezes_nao_duplica(tenant):
    _carregar(tenant)
    _carregar(tenant)
    assert _contagens(tenant) == ESPERADO


def test_nome_nao_e_configuravel(tenant):
    with engine_admin.begin() as conexao:
        carga.criar_clinica(conexao, tenant)
    with pytest.raises(IntegrityError) as falha, _sessao(tenant) as conexao:
        conexao.execute(text(
            "INSERT INTO campos_cadastro VALUES (:t, 'nome', 1, true)"
        ), {"t": tenant})
    assert falha.value.orig.diag.constraint_name == "ck_cadastro_campo"


def test_p1_exige_nascimento_e_permite_omitir_convenio(tenant):
    _carregar(tenant)
    gravar = Mock()
    with _sessao(tenant) as conexao:
        travada = SimpleNamespace(tenant_id=str(tenant), session=conexao)
        dados = {"nome": "Paciente Teste"}
        assert propor_agendamento(travada, dados, gravar_proposta=gravar) == "Qual é a data de nascimento do paciente?"
        gravar.assert_not_called()
        dados["data_nascimento"] = "2000-01-01"
        assert propor_agendamento(travada, dados, gravar_proposta=gravar) == gravar.return_value
        gravar.assert_called_once_with()


def test_proposta_bloqueia_so_por_configuracao_do_proprio_tenant(tenant):
    with engine_admin.begin() as conexao:
        carga.criar_clinica(conexao, tenant)
    gravar = Mock()
    with _sessao(tenant) as conexao, capture_logs() as eventos:
        travada = SimpleNamespace(tenant_id=str(tenant), session=conexao)
        dados = {"nome": "Paciente Teste", "data_nascimento": "2000-01-01"}
        assert propor_agendamento(travada, dados, gravar_proposta=gravar) == CADASTRO_NAO_CONFIGURADO
        gravar.assert_not_called()
        assert any(e["event"] == "cadastro não configurado" and e["tenant_id"] == str(tenant) for e in eventos)
        conexao.execute(text(
            "INSERT INTO campos_cadastro VALUES (:t, 'convenio', 2, false)"
        ), {"t": tenant})
        assert propor_agendamento(travada, {}, gravar_proposta=gravar) == "Qual é o nome completo do paciente?"
        gravar.assert_not_called()
        assert propor_agendamento(travada, {"nome": "Paciente Teste"}, gravar_proposta=gravar) == gravar.return_value
        gravar.assert_called_once_with()


def test_carga_restaura_valor_alterado(tenant):
    """Idempotente nos dois sentidos: rodar de novo volta ao dado ficticio."""
    _carregar(tenant)
    with _sessao(tenant) as conexao:
        conexao.execute(text("UPDATE conhecimento_clinica SET ativo = false"))
        conexao.execute(text("UPDATE regras_agendamento SET janela_cancelamento_horas = 1"))
    _carregar(tenant)
    with _sessao(tenant) as conexao:
        assert conexao.execute(text("SELECT bool_and(ativo) FROM conhecimento_clinica")).scalar()
        assert conexao.execute(text("SELECT janela_cancelamento_horas FROM regras_agendamento")).scalar() == 48


def test_passo_2_sem_o_passo_1_falha_sem_criar_nada(tenant):
    """A app_clinicas nao cria a clinica: sem o passo 1, a carga para."""
    with pytest.raises(carga.ErroCarga):
        with engine_app.begin() as conexao:
            carga.carregar_dados(conexao, tenant)
    assert _contagens(tenant) == dict.fromkeys(TABELAS, 0)


def test_carga_nao_toca_em_outra_clinica(tenant):
    outra = uuid.uuid4()
    try:
        _carregar(outra)
        _carregar(tenant)
        # Cada clinica tem exatamente os seus dados: a segunda carga nao somou nem
        # atualizou nada na primeira
        assert _contagens(outra) == ESPERADO
        assert _contagens(tenant) == ESPERADO
    finally:
        _apagar(outra)


def test_entradas_de_texto_tem_a_categoria_certa(tenant):
    _carregar(tenant)
    with _sessao(tenant) as conexao:
        linhas = conexao.execute(
            text("SELECT categoria, conteudo FROM conhecimento_clinica ORDER BY categoria")
        ).all()
    bloqueadas = [conteudo for categoria, conteudo in linhas if categoria == "bloqueado"]
    permitidas = [conteudo for categoria, conteudo in linhas if categoria == "permitido"]
    assert len(permitidas) == 6
    assert len(bloqueadas) == 1 and carga.MARCADOR_BLOQUEADO in bloqueadas[0]
    assert not any(carga.MARCADOR_BLOQUEADO in conteudo for conteudo in permitidas)


# Trechos de dado tabular que nao podem aparecer no texto livre (ADR 0014). Saem
# das mesmas constantes que a carga grava nas tabelas.
def _trechos_tabulares():
    trechos = [carga.CLINICA["endereco"], "Rua Fictícia", carga.CLINICA["telefone"],
               carga.CLINICA["telefone_plantao"], carga.CLINICA["email"], "R$", "250"]
    trechos += carga.CONVENIOS
    trechos += {especialidade for _, especialidade in carga.PROFISSIONAIS}
    trechos += [nome for nome, _ in carga.PROFISSIONAIS]
    trechos += [f"{carga.REGRAS['antecedencia_minima_horas']} horas",
                f"{carga.REGRAS['janela_cancelamento_horas']} horas",
                f"{carga.REGRAS['antecedencia_maxima_dias']} dias"]
    return trechos


# Horario como 08:00, 8h ou 13h30
HORA = re.compile(r"\b\d{1,2}(:\d{2}|h\d{0,2})\b")


def test_texto_livre_nao_repete_dado_com_tabela_propria(tenant):
    _carregar(tenant)
    with _sessao(tenant) as conexao:
        textos = [
            f"{titulo}\n{conteudo}"
            for titulo, conteudo in conexao.execute(
                text("SELECT titulo, conteudo FROM conhecimento_clinica")
            ).all()
        ]
    achados = [
        (trecho, texto[:40]) for texto in textos for trecho in _trechos_tabulares() if trecho in texto
    ]
    achados += [(hora.group(), texto[:40]) for texto in textos for hora in HORA.finditer(texto)]
    assert achados == []


def test_conferencia_de_dado_tabular_pega_um_vazamento():
    """Controle: a conferencia acima acusa um texto com endereco e horario."""
    texto = f"Estamos na {carga.CLINICA['endereco']}, das 08:00 as 12h"
    assert any(trecho in texto for trecho in _trechos_tabulares())
    assert HORA.search(texto)


# --- restricoes de conhecimento_clinica ----------------------------------------


def _entrada(tenant, titulo, categoria):
    with _sessao(tenant) as conexao:
        conexao.execute(
            text(
                "INSERT INTO conhecimento_clinica (tenant_id, titulo, conteudo, categoria) "
                "VALUES (:t, :ti, 'texto', :c)"
            ),
            {"t": str(tenant), "ti": titulo, "c": categoria},
        )


@pytest.fixture
def clinica_vazia(tenant):
    with engine_admin.begin() as conexao:
        carga.criar_clinica(conexao, tenant)
    return tenant


@pytest.mark.parametrize("categoria", ["outra", "Permitido", ""])
def test_categoria_desconhecida_e_recusada(clinica_vazia, categoria):
    with pytest.raises(IntegrityError) as erro:
        _entrada(clinica_vazia, "T", categoria)
    assert erro.value.orig.pgcode == "23514"


def test_categoria_e_obrigatoria(clinica_vazia):
    with pytest.raises(IntegrityError) as erro:
        _entrada(clinica_vazia, "T", None)
    assert erro.value.orig.pgcode == "23502"


def test_titulo_repetido_na_mesma_clinica_e_recusado(clinica_vazia):
    _entrada(clinica_vazia, "T", "permitido")
    with pytest.raises(IntegrityError) as erro:
        _entrada(clinica_vazia, "T", "bloqueado")
    assert erro.value.orig.pgcode == "23505"


def test_mesmo_titulo_em_outra_clinica_e_aceito(clinica_vazia):
    outra = uuid.uuid4()
    try:
        with engine_admin.begin() as conexao:
            carga.criar_clinica(conexao, outra)
        _entrada(clinica_vazia, "T", "permitido")
        _entrada(outra, "T", "permitido")
    finally:
        _apagar(outra)
