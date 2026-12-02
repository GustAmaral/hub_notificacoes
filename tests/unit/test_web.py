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


def test_painel_tem_login_com_token_e_botao_sair():
    html = _run(_get("/painel/")).text
    assert 'id="form-login"' in html and 'type="password"' in html
    assert 'id="botao-sair"' in html
    assert 'src="login.js"' in html

    js = _run(_get("/painel/login.js")).text
    assert "/estatisticas" in js and "X-Admin-Token" in js
    assert "sessionStorage" in _run(_get("/painel/app.js")).text


def test_tela_enviar_tem_formulario_completo():
    html = _run(_get("/painel/")).text
    for campo in ("enviar-canal", "enviar-tipo", "enviar-destino", "enviar-conteudo", "enviar-chave", "enviar-resultado"):
        assert f'id="{campo}"' in html
    assert 'value="discord"' in html and 'value="email"' in html

    js = _run(_get("/painel/enviar.js")).text
    assert '"/notificacoes"' in js and '"X-API-Key"' in js


def test_tela_historico_tem_filtros_tabela_e_atualizacao_automatica():
    html = _run(_get("/painel/")).text
    for elemento in ("historico-canal", "historico-status", "historico-auto", "historico-atualizar", "historico-linhas"):
        assert f'id="{elemento}"' in html
    assert 'value="entregue"' in html and 'value="falhou"' in html

    js = _run(_get("/painel/historico.js")).text
    assert "/historico?" in js and "5000" in js
    assert ".badge-entregue" in _run(_get("/painel/app.css")).text


def test_tela_estatisticas_tem_cartoes_e_barras_por_canal():
    html = _run(_get("/painel/")).text
    for elemento in ("kpi-total", "kpi-taxa", "kpi-latencia-media", "kpi-latencia-maxima", "estatisticas-barras"):
        assert f'id="{elemento}"' in html

    js = _run(_get("/painel/estatisticas.js")).text
    assert '"/estatisticas"' in js and "total_por_canal" in js
    assert ".barra-preenchida" in _run(_get("/painel/app.css")).text


def test_painel_trata_carregando_erro_de_rede_e_401():
    html = _run(_get("/painel/")).text
    assert 'id="historico-aviso"' in html and 'id="estatisticas-aviso"' in html

    nucleo = _run(_get("/painel/app.js")).text
    assert "status === 401" in nucleo and "sessao.sair(MOTIVO_401)" in nucleo
    for tela in ("historico.js", "estatisticas.js"):
        js = _run(_get(f"/painel/{tela}")).text
        assert '"carregando"' in js and '"erro"' in js and "Sem conexão com a API." in js
