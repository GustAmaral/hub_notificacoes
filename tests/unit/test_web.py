"""Testes do painel web estático servido em /painel (B1).

Rastreabilidade: RNF06 (usabilidade) e demonstração do deploy (versão no rodapé).
"""

import asyncio

from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app


async def _get(caminho):
    transport = ASGITransport(app=criar_app())
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(caminho)


def _run(coro):
    return asyncio.run(coro)


def test_painel_sem_barra_redireciona_para_o_index():
    resposta = _run(_get("/painel"))
    assert resposta.status_code in (307, 308)
    assert resposta.headers["location"].endswith("/painel/")


def test_painel_tem_abas_telas_e_rodape_com_versao():
    html = _run(_get("/painel/")).text
    for tela in ("enviar", "historico", "estatisticas"):
        assert f'href="#{tela}"' in html
        assert f'id="tela-{tela}"' in html
    assert 'id="versao"' in html


def test_painel_carrega_css_e_js_proprios():
    html = _run(_get("/painel/")).text
    assert 'href="app.css"' in html and 'src="app.js"' in html

    css = _run(_get("/painel/app.css"))
    js = _run(_get("/painel/app.js"))
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "/versao" in js.text
