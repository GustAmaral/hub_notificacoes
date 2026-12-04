"""Persistência de notificações, entregas e tentativas (épico 4, #77).

Rastreabilidade: RF05 e RF06 (envio e registro de cada tentativa), RNF02 e
RNF05 (histórico persistido e rastreável), e a máquina de estados do F1
aplicada a cada Entrega (#76): Enfileirada → EmEnvio → Entregue ou Falhou.
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text

from src.api.main import criar_app
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.domain.entidades import Notificacao, Tentativa
from src.domain.entrega import Entrega, EstadoEntrega
from src.domain.value_objects import Rota
from src.infrastructure.banco import criar_engine
from src.infrastructure.repositorio_notificacoes import RepositorioNotificacoesEmMemoria
from src.infrastructure.repositorio_notificacoes_sql import RepositorioNotificacoesSql
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria
from src.infrastructure.repositorio_tentativas_sql import RepositorioTentativasSql
from tests.conftest import AdapterFalso, cabecalho_sessao

ROTA = Rota(canal="email", destino="ana@exemplo.com")
IMPLEMENTACOES = ["memoria", "sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]


@pytest.fixture(params=IMPLEMENTACOES)
def repos(request):
    """Repositório de notificações e de tentativas da mesma implementação (e do mesmo banco)."""
    if request.param == "memoria":
        return RepositorioNotificacoesEmMemoria(), RepositorioTentativasEmMemoria()
    engine = request.getfixturevalue(f"engine_{request.param}")
    return RepositorioNotificacoesSql(engine), RepositorioTentativasSql(engine)


def _notificacao(aplicacao_id="app-1"):
    return Notificacao.nova(api_key="hub_live_abc12345", rota=ROTA, conteudo="Olá", tipo="alerta").da_aplicacao(aplicacao_id)


class TestContratoDoRepositorio:
    def test_rnf05_grava_e_le_a_notificacao_inteira(self, repos):
        notificacoes, _ = repos
        notificacao = _notificacao()
        notificacoes.salvar_notificacao(notificacao)

        assert notificacoes.buscar_notificacao(notificacao.id) == notificacao
        assert notificacoes.buscar_notificacao("nao-existe") is None

    def test_rnf05_entrega_e_regravada_a_cada_transicao(self, repos):
        notificacoes, _ = repos
        notificacao = _notificacao()
        entrega = Entrega.nova(notificacao.id, ROTA).aceitar()
        notificacoes.salvar_entrega(entrega)
        reagendada = entrega.despachar().registrar_falha("SMTP timeout").reagendar(
            3, datetime.now(timezone.utc) + timedelta(minutes=5))
        notificacoes.salvar_entrega(reagendada)

        lida = notificacoes.buscar_entrega(entrega.id)
        assert lida == reagendada
        assert (lida.estado, lida.tentativas, lida.ultimo_erro) == (EstadoEntrega.REAGENDADA, 1, "SMTP timeout")
        assert notificacoes.entregas_da_notificacao(notificacao.id) == [reagendada]

    def test_rnf05_entregas_da_notificacao_na_ordem_de_criacao(self, repos):
        notificacoes, _ = repos
        notificacao = _notificacao()
        discord = Entrega.nova(notificacao.id, Rota("discord", "https://discord.com/api/webhooks/1/a"))
        email = Entrega.nova(notificacao.id, ROTA)
        outra = Entrega.nova("outra-notificacao", ROTA)
        for entrega in (discord, email, outra):
            notificacoes.salvar_entrega(entrega)

        assert [e.id for e in notificacoes.entregas_da_notificacao(notificacao.id)] == [discord.id, email.id]
        assert notificacoes.buscar_entrega("nao-existe") is None

    def test_rf06_tentativas_da_entrega(self, repos):
        _, tentativas = repos
        primeira = Tentativa.registrar_falha("email", "ana@exemplo.com", 5000.0, "timeout").da_entrega("e-1")
        segunda = Tentativa.registrar_sucesso("email", "ana@exemplo.com", 120.0).da_entrega("e-1")
        de_outra = Tentativa.registrar_sucesso("email", "ana@exemplo.com", 90.0).da_entrega("e-2")
        for tentativa in (primeira, segunda, de_outra):
            tentativas.salvar(tentativa)

        assert tentativas.da_entrega("e-1") == [primeira, segunda]


class TestMigracaoDoHistoricoAntigo:
    def test_rnf02_banco_antigo_ganha_a_coluna_entrega_id_e_mantem_as_tentativas(self, url_sqlite_arquivo):
        antigo = create_engine(url_sqlite_arquivo)
        with antigo.begin() as conexao:  # esquema de antes do #77, sem entrega_id
            conexao.execute(text(
                "CREATE TABLE tentativas (seq INTEGER PRIMARY KEY AUTOINCREMENT, id VARCHAR(36) NOT NULL UNIQUE, "
                "canal VARCHAR(20) NOT NULL, destino TEXT NOT NULL, status VARCHAR(20) NOT NULL, "
                "latencia_ms FLOAT NOT NULL, erro TEXT, timestamp VARCHAR(40) NOT NULL)"))
            conexao.execute(text(
                "INSERT INTO tentativas (id, canal, destino, status, latencia_ms, erro, timestamp) "
                "VALUES ('t-antiga', 'email', 'ana@exemplo.com', 'entregue', 10.0, NULL, '2026-12-01T10:00:00+00:00')"))
        antigo.dispose()

        repositorio = RepositorioTentativasSql(criar_engine(url_sqlite_arquivo))
        repositorio.salvar(Tentativa.registrar_sucesso("email", "ana@exemplo.com", 20.0).da_entrega("e-1"))

        tentativas = repositorio.listar()
        assert [(t.id, t.entrega_id) for t in tentativas][0] == ("t-antiga", None)
        assert tentativas[1].entrega_id == "e-1"

    def test_rnf02_migracao_pode_rodar_de_novo(self, url_sqlite_arquivo):
        criar_engine(url_sqlite_arquivo)
        criar_engine(url_sqlite_arquivo)  # a coluna já existe: não tenta criar de novo


class TestCasoDeUso:
    def _caso_uso(self, falhar=False):
        notificacoes, tentativas = RepositorioNotificacoesEmMemoria(), RepositorioTentativasEmMemoria()
        caso_uso = EnviarNotificacao(repositorio=tentativas, notificacoes=notificacoes,
                                     adaptadores={"email": AdapterFalso(canal="email", falhar=falhar)})
        return caso_uso, notificacoes, tentativas

    def _entrada(self):
        return EntradaNotificacao(api_key="hub_live_abc12345", canal="email", destino="ana@exemplo.com",
                                  conteudo="Olá", tipo="alerta", aplicacao_id="app-1")

    def test_rf05_aceite_grava_a_notificacao_com_a_aplicacao_e_a_entrega_enfileirada(self):
        caso_uso, notificacoes, tentativas = self._caso_uso()

        notificacao = caso_uso.aceitar(self._entrada())

        assert notificacoes.buscar_notificacao(notificacao.id).aplicacao_id == "app-1"
        [entrega] = notificacoes.entregas_da_notificacao(notificacao.id)
        assert (entrega.estado, entrega.tentativas, entrega.rota) == (EstadoEntrega.ENFILEIRADA, 0, ROTA)
        assert tentativas.listar() == []

    def test_rf06_entrega_com_sucesso_fica_entregue_e_a_tentativa_aponta_para_ela(self):
        caso_uso, notificacoes, tentativas = self._caso_uso()
        notificacao = caso_uso.aceitar(self._entrada())

        tentativa = caso_uso.entregar(notificacao)

        [entrega] = notificacoes.entregas_da_notificacao(notificacao.id)
        assert (entrega.estado, entrega.tentativas, entrega.ultimo_erro) == (EstadoEntrega.ENTREGUE, 1, None)
        assert tentativa.entrega_id == entrega.id
        assert tentativas.da_entrega(entrega.id) == [tentativa]

    def test_rf06_falha_do_provedor_fica_falhou_com_o_erro(self):
        caso_uso, notificacoes, tentativas = self._caso_uso(falhar=True)
        notificacao = caso_uso.aceitar(self._entrada())

        caso_uso.entregar(notificacao)

        [entrega] = notificacoes.entregas_da_notificacao(notificacao.id)
        assert entrega.estado == EstadoEntrega.FALHOU and entrega.ultimo_erro
        assert tentativas.da_entrega(entrega.id)[0].status.value == "falhou"

    def test_rf05_entregar_de_novo_sem_entrega_na_fila_e_recusado(self):
        caso_uso, _, _ = self._caso_uso()
        notificacao = caso_uso.aceitar(self._entrada())
        caso_uso.entregar(notificacao)

        with pytest.raises(ValueError):
            caso_uso.entregar(notificacao)


def _chamar(app, metodo, caminho, headers=None, **kwargs):
    async def chamar():
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="https://testserver") as cliente:
            return await cliente.request(metodo, caminho, headers=headers or {}, **kwargs)

    return asyncio.run(chamar())


class TestPelaApi:
    def test_rnf05_envio_pela_api_grava_notificacao_entrega_e_tentativa_no_banco(
        self, url_sqlite_arquivo, monkeypatch, admin_configurado
    ):
        monkeypatch.setenv("DATABASE_URL", url_sqlite_arquivo)
        app = criar_app()
        sessao = cabecalho_sessao(app)
        loja = _chamar(app, "POST", "/aplicacoes", sessao, json={"nome": "Loja Online"}).json()
        chave = _chamar(app, "POST", "/api-keys", sessao, json={"aplicacao_id": loja["id"], "canais": ["email"]}).json()
        corpo = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}

        resposta = _chamar(app, "POST", "/notificacoes", {"X-API-Key": chave["chave"]}, json=corpo)
        assert resposta.status_code == 202

        reiniciada = criar_app()  # lê do mesmo banco
        notificacao_id = resposta.json()["notificacao_id"]
        notificacao = reiniciada.state.notificacoes.buscar_notificacao(notificacao_id)
        [entrega] = reiniciada.state.notificacoes.entregas_da_notificacao(notificacao_id)
        assert notificacao.aplicacao_id == loja["id"]
        assert notificacao.api_key == chave["prefixo"]  # só o prefixo (RNF03)
        assert entrega.estado == EstadoEntrega.ENTREGUE  # e-mail simulado, sem SMTP_HOST
        assert [t.status.value for t in RepositorioTentativasSql(reiniciada.state.engine).da_entrega(entrega.id)] == ["entregue"]
