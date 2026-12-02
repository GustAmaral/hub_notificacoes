"""Testes dos repositórios de tentativas: em memória e SQL (SQLAlchemy).

Rastreabilidade: RF06 (registro de tentativa), RF14 (contagens), RNF02 e
RNF05 (o histórico sobrevive a reinícios e é consultável) e RN07 (tentativa
gravada não é apagada). Os mesmos testes rodam nas duas implementações.
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine

from src.api.main import criar_app
from src.domain.entidades import StatusTentativa, Tentativa
from src.infrastructure.banco import URL_PADRAO, criar_engine, normalizar_url
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria
from src.infrastructure.repositorio_tentativas_sql import RepositorioTentativasSql
from tests.conftest import autenticador_com_chaves, cabecalho_sessao


@pytest.fixture(params=["memoria", "sqlite", pytest.param("postgres", marks=pytest.mark.postgres)])
def repositorio(request):
    if request.param == "memoria":
        return RepositorioTentativasEmMemoria()
    return RepositorioTentativasSql(request.getfixturevalue(f"engine_{request.param}"))


def _tres_tentativas():
    return [
        Tentativa.registrar_sucesso("discord", "https://discord.com/api/webhooks/1/a", 12.5),
        Tentativa.registrar_falha("email", "ana@exemplo.com", 5000.0, "Servidor SMTP não respondeu em 10 s"),
        Tentativa.registrar_sucesso("discord", "https://discord.com/api/webhooks/1/a", 30.25),
    ]


class TestContratoDoRepositorio:
    def test_rf06_repositorio_comeca_vazio(self, repositorio):
        assert repositorio.listar() == []

    def test_rf06_lista_na_ordem_de_gravacao_com_todos_os_campos(self, repositorio):
        gravadas = _tres_tentativas()
        for tentativa in gravadas:
            repositorio.salvar(tentativa)

        assert repositorio.listar() == gravadas

    def test_rf14_contagens_por_canal_e_status(self, repositorio):
        for tentativa in _tres_tentativas():
            repositorio.salvar(tentativa)

        assert repositorio.contar_por_canal("discord") == 2
        assert repositorio.contar_por_canal("sms") == 0
        assert repositorio.contar_por_status(StatusTentativa.FALHOU) == 1
        assert repositorio.contar_por_status(StatusTentativa.ENTREGUE) == 2

    def test_rnf05_listar_devolve_copia(self, repositorio):
        repositorio.salvar(_tres_tentativas()[0])
        repositorio.listar().clear()
        assert len(repositorio.listar()) == 1



def test_rn07_repositorio_sql_nao_oferece_como_apagar_tentativas(engine_sqlite):
    repositorio = RepositorioTentativasSql(engine_sqlite)
    assert not hasattr(repositorio, "limpar")


class TestPersistencia:
    def test_rnf02_historico_sobrevive_a_reinicio(self, url_sqlite_arquivo):
        url = url_sqlite_arquivo
        tentativa = _tres_tentativas()[1]
        RepositorioTentativasSql(criar_engine(url)).salvar(tentativa)

        depois_do_reinicio = RepositorioTentativasSql(criar_engine(url))

        assert depois_do_reinicio.listar() == [tentativa]

    def test_rnf02_app_le_database_url_e_mantem_o_historico_entre_subidas(
        self, url_sqlite_arquivo, monkeypatch, admin_configurado
    ):
        monkeypatch.setenv("DATABASE_URL", url_sqlite_arquivo)
        corpo = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}

        app = criar_app(autenticador=autenticador_com_chaves("chave"))
        resposta = asyncio.run(_chamar(app, "POST", "/notificacoes", json=corpo, headers={"X-API-Key": "chave"}))
        assert resposta.status_code == 202

        segunda_subida = criar_app()
        historico = asyncio.run(
            _chamar(segunda_subida, "GET", "/historico", headers=cabecalho_sessao(segunda_subida))
        ).json()
        assert [(h["canal"], h["destino_mascarado"]) for h in historico] == [("email", "a***@exemplo.com")]


async def _chamar(app, metodo, caminho, **kwargs):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(metodo, caminho, **kwargs)


class TestUrlDoBanco:
    @pytest.mark.parametrize(
        "url, esperada",
        [
            (None, URL_PADRAO),
            ("  ", URL_PADRAO),
            ("postgres://u:s@host:5432/hub", "postgresql+psycopg://u:s@host:5432/hub"),
            ("postgresql://u:s@host/hub", "postgresql+psycopg://u:s@host/hub"),
            ("postgresql+psycopg://u:s@host/hub", "postgresql+psycopg://u:s@host/hub"),
            ("sqlite:///outro.db", "sqlite:///outro.db"),
        ],
    )
    def test_rnf02_normaliza_a_url(self, url, esperada):
        assert normalizar_url(url) == esperada

    def test_rnf02_url_do_render_usa_o_driver_psycopg(self):
        # Só monta a engine (sem conectar): prova que o driver do PostgreSQL está instalado.
        engine = create_engine(normalizar_url("postgres://u:s@host:5432/hub"))
        assert (engine.dialect.name, engine.dialect.driver) == ("postgresql", "psycopg")

    def test_rnf02_padrao_e_o_sqlite_local_ignorado_no_git(self):
        assert URL_PADRAO == "sqlite:///hub.db"
        assert "hub.db" in open(".gitignore", encoding="utf-8").read().split()
