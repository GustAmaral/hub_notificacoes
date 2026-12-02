"""Testes do esqueleto da API (A1): saúde, versão, painel e consultas administrativas."""

import asyncio

from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app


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


def test_historico_exige_token(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    assert _run(_get("/historico")).status_code == 401
    assert _run(_get("/historico", {"X-Admin-Token": "errado"})).status_code == 401


def test_historico_sem_admin_token_configurado_nega_acesso(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    assert _run(_get("/historico", {"X-Admin-Token": ""})).status_code == 401


def test_historico_com_token_devolve_contrato(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    resposta = _run(_get("/historico", {"X-Admin-Token": "segredo"}))
    assert resposta.status_code == 200
    item = resposta.json()[0]
    assert set(item) == {"id", "canal", "destino_mascarado", "status", "latencia_ms", "erro", "timestamp"}


def test_historico_filtra_por_canal_status_e_limite(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    cab = {"X-Admin-Token": "segredo"}
    assert {i["canal"] for i in _run(_get("/historico?canal=email", cab)).json()} == {"email"}
    assert {i["status"] for i in _run(_get("/historico?status=falhou", cab)).json()} == {"falhou"}
    assert len(_run(_get("/historico?limite=1", cab)).json()) == 1


def test_estatisticas_exige_token_e_devolve_contrato(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "segredo")
    assert _run(_get("/estatisticas")).status_code == 401
    corpo = _run(_get("/estatisticas", {"X-Admin-Token": "segredo"})).json()
    assert set(corpo) == {
        "total", "taxa_sucesso", "latencia_media_ms", "latencia_maxima_ms", "canal_mais_usado", "total_por_canal",
    }
