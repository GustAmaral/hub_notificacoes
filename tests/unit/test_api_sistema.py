"""Testes do esqueleto da API (A1): saúde, versão, painel e consultas administrativas."""

import asyncio

from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from tests.conftest import cabecalho_sessao


async def _get(caminho, headers=None):
    transport = ASGITransport(app=criar_app())
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(caminho, headers=headers)


def _run(coro):
    return asyncio.run(coro)


def test_health_responde_ok():
    resposta = _run(_get("/health"))
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_versao_usa_commit_do_render(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc1234def")
    corpo = _run(_get("/versao")).json()
    assert corpo["commit"] == "abc1234def"
    assert corpo["versao"]


def test_versao_sem_variavel_devolve_local(monkeypatch):
    monkeypatch.delenv("RENDER_GIT_COMMIT", raising=False)
    monkeypatch.delenv("GIT_SHA", raising=False)
    assert _run(_get("/versao")).json()["commit"] == "local"


def test_painel_serve_index_html():
    resposta = _run(_get("/painel/"))
    assert resposta.status_code == 200
    assert "Hub Unificado" in resposta.text


def test_rf15_historico_e_estatisticas_exigem_sessao():
    for caminho in ("/historico", "/estatisticas"):
        assert _run(_get(caminho)).status_code == 401


def test_rf15_token_antigo_de_administrador_nao_vale_mais(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    assert _run(_get("/historico", {"X-Admin-Token": "segredo"})).status_code == 401


def test_rf14_estatisticas_com_sessao_devolve_contrato(admin_configurado):
    app = criar_app()
    corpo = _run(_get_app(app, "/estatisticas", cabecalho_sessao(app))).json()
    assert set(corpo) == {
        "total", "taxa_sucesso", "latencia_media_ms", "latencia_maxima_ms", "canal_mais_usado", "total_por_canal",
    }


async def _get_app(app, caminho, headers):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(caminho, headers=headers)

