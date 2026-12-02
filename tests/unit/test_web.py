"""Testes do painel web estático servido em /painel (B1 a B7).

Rastreabilidade: RNF06 (usabilidade), RF13/RF14 (telas de consulta) e
demonstração do deploy (versão no rodapé). O roteiro manual de ponta a
ponta fica em docs/DEMO_CHECKLIST.md.
"""

import asyncio
import re
from pathlib import Path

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


def test_rf15_login_e01_pede_email_e_senha():
    """Protótipo E01: título, "Acesso do administrador", e-mail, senha, erro e Entrar (#67)."""
    html = _run(_get("/painel/")).text
    for trecho in ('id="form-login"', 'id="login-email"', 'type="email"', 'id="login-senha"',
                   'type="password"', 'id="login-erro"', 'id="login-entrar"', "Acesso do administrador"):
        assert trecho in html, trecho
    assert 'id="login-token"' not in html

    js = _run(_get("/painel/login.js")).text
    assert '"/auth/login"' in js and "Credenciais inválidas." in js and "Retry-After" in js


def test_rf15_cabecalho_mostra_o_usuario_e_sair():
    html = _run(_get("/painel/")).text
    assert 'id="usuario-atual"' in html and 'id="botao-sair"' in html
    nucleo = _run(_get("/painel/app.js")).text
    assert '"/auth/me"' in nucleo and '"/auth/logout"' in nucleo


def test_rnf03_painel_nao_guarda_token_de_administrador():
    """A sessão é o cookie HttpOnly da API; nenhum arquivo do painel lida com token (#67)."""
    pasta = Path(__file__).resolve().parents[2] / "src" / "web" / "static"
    for arquivo in pasta.iterdir():
        texto = arquivo.read_text(encoding="utf-8")
        for proibido in ("X-Admin-Token", "adminToken", "localStorage"):
            assert proibido not in texto, f"{arquivo.name} cita {proibido}"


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
    # Troca de filtro com carga em andamento: força a carga nova e descarta a resposta antiga.
    assert "carregar({ forcar: true })" in js and "minha === geracao" in js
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


def test_painel_responde_200_com_os_elementos_principais():
    resposta = _run(_get("/painel/"))
    assert resposta.status_code == 200
    assert resposta.headers["content-type"].startswith("text/html")
    html = resposta.text
    for elemento in ("form-login", "topo", "usuario-atual", "botao-sair", "versao",
                     "tela-enviar", "tela-historico", "tela-estatisticas"):
        assert f'id="{elemento}"' in html, elemento


def test_todo_arquivo_referenciado_pelo_painel_existe():
    html = _run(_get("/painel/")).text
    arquivos = re.findall(r'(?:src|href)="([\w-]+\.(?:js|css))"', html)
    assert len(arquivos) >= 6
    for arquivo in arquivos:
        assert _run(_get(f"/painel/{arquivo}")).status_code == 200, arquivo


def test_checklist_da_demo_cobre_os_quatro_fluxos():
    checklist = Path(__file__).resolve().parents[2] / "docs" / "DEMO_CHECKLIST.md"
    texto = checklist.read_text(encoding="utf-8")
    for fluxo in ("## 1. Login", "## 2. Envio", "## 3. Histórico", "## 4. Estatísticas"):
        assert fluxo in texto



VARIAVEIS_DO_SERVIDOR = ("ADMIN_TOKEN", "HUB_API_KEYS", "DISCORD_WEBHOOK_URL", "SMTP_", "DATABASE_URL", "SECRET_KEY")


def test_painel_nao_expoe_nomes_de_variaveis_do_servidor():
    """[RNF03] Nenhum texto do painel cita variáveis de ambiente do servidor (#59)."""
    pasta = Path(__file__).resolve().parents[2] / "src" / "web" / "static"
    for arquivo in pasta.iterdir():
        texto = arquivo.read_text(encoding="utf-8")
        for variavel in VARIAVEIS_DO_SERVIDOR:
            assert variavel not in texto, f"{arquivo.name} cita {variavel}"


def test_e02_e03_tela_aplicacoes_tem_lista_filtros_paginacao_e_formulario():
    """[RF10] Telas E02 (lista) e E03 (cadastro e edição) de aplicações (#70)."""
    html = _run(_get("/painel/")).text
    assert 'href="#aplicacoes"' in html and 'id="tela-aplicacoes"' in html
    for elemento in ("aplicacoes-busca", "aplicacoes-status", "aplicacoes-linhas", "aplicacoes-paginacao",
                     "aplicacoes-nova", "aplicacoes-form", "aplicacao-nome", "aplicacao-descricao",
                     "aplicacao-ativa", "aplicacoes-form-erro"):
        assert f'id="{elemento}"' in html
    assert 'href="#aplicacoes/nova"' in html
    assert "Desativar uma aplicação impede o uso de todas as suas API Keys." in html
    assert 'src="aplicacoes.js"' in html


def test_e02_e03_script_usa_as_rotas_de_aplicacoes_sem_innerhtml():
    js = _run(_get("/painel/aplicacoes.js")).text
    for trecho in ("/aplicacoes?", "\"ativar\"", "\"desativar\"", '"PUT"', '"POST"', 'registrarTela("aplicacoes"'):
        assert trecho in js
    assert "innerHTML" not in js


def test_e04_e05_tela_api_keys_tem_lista_filtros_e_formulario():
    """[RF11] Telas E04 (lista) e E05 (gerar chave) de API Keys (#75)."""
    html = _run(_get("/painel/")).text
    assert 'href="#chaves"' in html and 'id="tela-chaves"' in html and 'src="chaves.js"' in html
    for elemento in ("chaves-aplicacao", "chaves-status", "chaves-linhas", "chaves-gerar", "chaves-form",
                     "chave-aplicacao", "chave-limite", "chave-expira", "chave-gerada", "chave-valor", "chave-copiar"):
        assert f'id="{elemento}"' in html
    assert 'value="discord"' in html and 'value="email"' in html
    assert "A chave em claro nunca é exibida novamente (RN06)." in html


def test_rn06_script_das_chaves_apaga_a_chave_ao_sair_e_nao_monta_html():
    js = _run(_get("/painel/chaves.js")).text
    for trecho in ("/api-keys", "/revogar", 'registrarTela("chaves"', "aoSair: apagarChave", "clipboard"):
        assert trecho in js
    assert "innerHTML" not in js
    assert "sessionStorage" not in js and "localStorage" not in js
