"""Consulta de notificações: lista com filtros (Q01, #80) e detalhe (Q02, #81).

Rastreabilidade: RF13 (histórico com filtros), UC07, RF15 (só com sessão)
e RNF03 (destino mascarado e só o prefixo da chave).
"""

import asyncio
import dataclasses
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.application.consulta_notificacoes import estado_da_notificacao
from src.domain.aplicacao import Aplicacao
from src.domain.entidades import Notificacao, Tentativa
from src.domain.entrega import Entrega, EstadoEntrega
from src.domain.value_objects import Rota
from src.infrastructure.repositorio_notificacoes import FiltroNotificacoes, RepositorioNotificacoesEmMemoria
from src.infrastructure.repositorio_notificacoes_sql import RepositorioNotificacoesSql
from tests.conftest import cabecalho_sessao

WEBHOOK = "https://discord.com/api/webhooks/123456/token-secreto-a1b2"
EMAIL = Rota("email", "ana@exemplo.com")
DISCORD = Rota("discord", WEBHOOK)
HOJE = datetime.now(timezone.utc).replace(microsecond=0)


def _notificacao(aplicacao_id, criada_em, conteudo="Olá"):
    nova = Notificacao.nova(api_key="hub_live_abc12345", rota=EMAIL, conteudo=conteudo, tipo="alerta")
    return dataclasses.replace(nova.da_aplicacao(aplicacao_id), criada_em=criada_em.isoformat())


def _entregue(notificacao_id, rota):
    return Entrega.nova(notificacao_id, rota).aceitar().despachar().confirmar_entrega()


def _falhou(notificacao_id, rota):
    return Entrega.nova(notificacao_id, rota).aceitar().despachar().registrar_falha("SMTP timeout")


@pytest.fixture(params=["memoria", "sqlite", pytest.param("postgres", marks=pytest.mark.postgres)])
def repo(request):
    if request.param == "memoria":
        return RepositorioNotificacoesEmMemoria()
    return RepositorioNotificacoesSql(request.getfixturevalue(f"engine_{request.param}"))


@pytest.fixture
def cenario(repo):
    """Quatro notificações: hoje (loja, e-mail entregue), ontem (loja, discord falhou e e-mail
    entregue), anteontem (rh, e-mail falhou) e há 10 dias (rh, e-mail entregue)."""
    dados = [
        ("loja", HOJE, [_entregue, EMAIL]),
        ("loja", HOJE - timedelta(days=1), [_falhou, DISCORD, _entregue, EMAIL]),
        ("rh", HOJE - timedelta(days=2), [_falhou, EMAIL]),
        ("rh", HOJE - timedelta(days=10), [_entregue, EMAIL]),
    ]
    ids = []
    for aplicacao, criada_em, pares in dados:
        notificacao = _notificacao(aplicacao, criada_em)
        repo.salvar_notificacao(notificacao)
        for fabrica, rota in zip(pares[::2], pares[1::2]):
            repo.salvar_entrega(fabrica(notificacao.id, rota))
        ids.append(notificacao.id)
    return ids


def _ids(repo, **filtro):
    itens, _ = repo.listar(FiltroNotificacoes(**filtro))
    return [n.id for n, _ in itens]


class TestListaNoRepositorio:
    def test_rf13_mais_novas_primeiro_com_as_entregas(self, repo, cenario):
        itens, total = repo.listar(FiltroNotificacoes())
        assert [n.id for n, _ in itens] == cenario and total == 4
        assert [e.rota.canal for e in itens[1][1]] == ["discord", "email"]

    def test_rf13_filtra_por_aplicacao(self, repo, cenario):
        assert _ids(repo, aplicacao_id="rh") == cenario[2:]

    def test_rf13_canal_e_estado_valem_para_a_mesma_entrega(self, repo, cenario):
        assert _ids(repo, canal="discord") == [cenario[1]]
        assert _ids(repo, estado=EstadoEntrega.FALHOU) == [cenario[1], cenario[2]]
        assert _ids(repo, canal="email", estado=EstadoEntrega.FALHOU) == [cenario[2]]
        assert _ids(repo, canal="discord", estado=EstadoEntrega.ENTREGUE) == []

    def test_rf13_periodo_inclui_os_dois_dias(self, repo, cenario):
        anteontem, ontem = (HOJE - timedelta(days=2)).date(), (HOJE - timedelta(days=1)).date()
        assert _ids(repo, de=anteontem, ate=ontem) == [cenario[1], cenario[2]]
        assert _ids(repo, de=HOJE.date()) == [cenario[0]]
        assert _ids(repo, ate=(HOJE - timedelta(days=3)).date()) == [cenario[3]]

    def test_rf13_pagina_e_total_filtrado(self, repo, cenario):
        itens, total = repo.listar(FiltroNotificacoes(pagina=2, por_pagina=3))
        assert [n.id for n, _ in itens] == [cenario[3]] and total == 4
        _, total_rh = repo.listar(FiltroNotificacoes(aplicacao_id="rh", por_pagina=1))
        assert total_rh == 2


class TestEstadoDaNotificacao:
    def test_uc07_pendente_pesa_mais_que_entregue(self):
        assert estado_da_notificacao([_entregue("n", EMAIL), _falhou("n", DISCORD)]) == EstadoEntrega.FALHOU
        assert estado_da_notificacao([_entregue("n", EMAIL)]) == EstadoEntrega.ENTREGUE
        assert estado_da_notificacao([]) is None


def _chamar(app, metodo, caminho, headers=None, **kwargs):
    async def chamar():
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="https://testserver") as cliente:
            return await cliente.request(metodo, caminho, headers=headers or {}, **kwargs)

    return asyncio.run(chamar())


@pytest.fixture
def app_com_dados(admin_configurado):
    app = criar_app()
    loja = Aplicacao.nova("Loja Online")
    app.state.aplicacoes.salvar(loja)
    notificacao = _notificacao(loja.id, HOJE, "Pedido 8841 enviado")
    app.state.notificacoes.salvar_notificacao(notificacao)
    discord, email = _entregue(notificacao.id, DISCORD), _falhou(notificacao.id, EMAIL)
    for entrega in (discord, email):
        app.state.notificacoes.salvar_entrega(entrega)
    app.state.tentativas.salvar(Tentativa.registrar_sucesso("discord", WEBHOOK, 182.4).da_entrega(discord.id))
    app.state.tentativas.salvar(Tentativa.registrar_falha("email", EMAIL.destino, 5012.0, "SMTP timeout").da_entrega(email.id))
    antiga = _notificacao(None, HOJE - timedelta(days=5))  # sem aplicação (antes do #77)
    app.state.notificacoes.salvar_notificacao(antiga)
    app.state.notificacoes.salvar_entrega(_entregue(antiga.id, EMAIL))
    return app, loja, notificacao


class TestApi:
    def test_rf15_lista_e_detalhe_exigem_sessao(self, app_com_dados):
        app, _, notificacao = app_com_dados
        assert _chamar(app, "GET", "/notificacoes").status_code == 401
        assert _chamar(app, "GET", f"/notificacoes/{notificacao.id}").status_code == 401

    def test_rf13_lista_com_aplicacao_estado_tentativas_e_destino_mascarado(self, app_com_dados):
        app, loja, notificacao = app_com_dados
        corpo = _chamar(app, "GET", "/notificacoes", cabecalho_sessao(app)).json()

        assert (corpo["total"], corpo["pagina"], corpo["por_pagina"]) == (2, 1, 20)
        primeira, antiga = corpo["itens"]
        assert (primeira["id"], primeira["aplicacao_nome"], primeira["estado"], primeira["tentativas"]) == (
            notificacao.id, "Loja Online", "falhou", 2)
        assert primeira["chave_prefixo"] == "hub_live_abc12345"
        assert [e["destino_mascarado"] for e in primeira["entregas"]] == ["discord.com/…/a1b2", "a***@exemplo.com"]
        assert WEBHOOK not in str(corpo) and "ana@exemplo.com" not in str(corpo)
        assert antiga["aplicacao_nome"] == "(sem aplicação)"

    def test_rf13_filtros_pela_query_string(self, app_com_dados):
        app, loja, notificacao = app_com_dados
        sessao = cabecalho_sessao(app)

        def ids(consulta):
            resposta = _chamar(app, "GET", f"/notificacoes{consulta}", sessao)
            assert resposta.status_code == 200, resposta.text
            return [i["id"] for i in resposta.json()["itens"]]

        assert ids(f"?aplicacao_id={loja.id}") == [notificacao.id]
        assert ids("?canal=DISCORD") == [notificacao.id]
        assert ids("?status=falhou&canal=email") == [notificacao.id]
        assert ids(f"?de={HOJE.date()}") == [notificacao.id]
        assert ids("?pagina=2&por_pagina=1") != [notificacao.id]

    @pytest.mark.parametrize("consulta", ["?status=talvez", "?de=ontem", "?pagina=0", "?por_pagina=101",
                                          f"?de={date(2026, 12, 5)}&ate={date(2026, 12, 1)}"])
    def test_rf13_filtro_invalido_responde_422(self, app_com_dados, consulta):
        app, _, _ = app_com_dados
        assert _chamar(app, "GET", f"/notificacoes{consulta}", cabecalho_sessao(app)).status_code == 422

    def test_rf13_detalhe_com_entregas_e_tentativas(self, app_com_dados):
        app, _, notificacao = app_com_dados
        corpo = _chamar(app, "GET", f"/notificacoes/{notificacao.id}", cabecalho_sessao(app)).json()

        assert (corpo["conteudo"], corpo["aplicacao_nome"], corpo["estado"]) == ("Pedido 8841 enviado", "Loja Online", "falhou")
        discord, email = corpo["entregas"]
        assert (discord["canal"], discord["estado"], len(discord["historico"])) == ("discord", "entregue", 1)
        assert (email["estado"], email["ultimo_erro"]) == ("falhou", "SMTP timeout")
        assert email["historico"][0] | {"id": None, "timestamp": None} == {
            "id": None, "status": "falhou", "latencia_ms": 5012.0, "erro": "SMTP timeout", "timestamp": None}
        assert WEBHOOK not in str(corpo)

    def test_rf13_detalhe_de_id_inexistente_responde_404(self, app_com_dados):
        app, _, _ = app_com_dados
        assert _chamar(app, "GET", "/notificacoes/nao-existe", cabecalho_sessao(app)).status_code == 404

    def test_rf01_post_continua_com_api_key_e_get_com_sessao(self, app_com_dados):
        app, _, _ = app_com_dados
        corpo = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}
        assert _chamar(app, "POST", "/notificacoes", cabecalho_sessao(app), json=corpo).status_code == 401
