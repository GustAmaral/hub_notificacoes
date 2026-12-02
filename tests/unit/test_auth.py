"""Testes do login por sessão com cookie assinado (épico 2, #66).

Rastreabilidade: RF15 (autenticação do administrador) e RNF03 (cookie
HttpOnly/Secure/SameSite, sessão assinada, bloqueio por tentativas).
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.application.login import LimitadorTentativasLogin, ServicoLogin
from src.application.sessoes import GerenciadorSessoes, carregar_segredo
from src.domain.administrador import Administrador
from tests.conftest import ADMIN_EMAIL_TESTE, ADMIN_SENHA_TESTE, cabecalho_sessao


class RelogioFalso:
    def __init__(self, agora=1_000_000.0):
        self.agora = agora

    def __call__(self):
        return self.agora


async def _chamar(app, metodo, caminho, **kwargs):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="https://testserver") as client:
        return await client.request(metodo, caminho, **kwargs)


def _login(app, email=ADMIN_EMAIL_TESTE, senha=ADMIN_SENHA_TESTE):
    return asyncio.run(_chamar(app, "POST", "/auth/login", json={"email": email, "senha": senha}))


def _me(app, headers=None):
    return asyncio.run(_chamar(app, "GET", "/auth/me", headers=headers or {}))


def _com_relogio(app, relogio):
    """Troca sessões e limitador por versões com relógio controlado pelo teste."""
    app.state.sessoes = GerenciadorSessoes(b"k" * 32, relogio=relogio)
    app.state.login = ServicoLogin(app.state.administradores, app.state.sessoes, LimitadorTentativasLogin(relogio=relogio))
    return app


@pytest.fixture
def app(admin_configurado):
    return criar_app()


class TestLogin:
    def test_rf15_credenciais_certas_devolvem_o_admin_e_um_cookie_protegido(self, app):
        resposta = _login(app)

        assert resposta.status_code == 200
        assert resposta.json()["email"] == ADMIN_EMAIL_TESTE
        cookie = resposta.headers["set-cookie"].lower()
        for atributo in ("hub_sessao=", "httponly", "secure", "samesite=strict", "path=/", "max-age=28800"):
            assert atributo in cookie

    def test_rf15_email_com_maiusculas_e_espacos_entra(self, app):
        assert _login(app, email=f"  {ADMIN_EMAIL_TESTE.upper()} ").status_code == 200

    @pytest.mark.parametrize("email, senha", [(ADMIN_EMAIL_TESTE, "senha-errada-1"), ("ninguem@hub.test", ADMIN_SENHA_TESTE)])
    def test_rnf03_senha_errada_e_email_desconhecido_tem_a_mesma_resposta(self, app, email, senha):
        resposta = _login(app, email, senha)
        assert (resposta.status_code, resposta.json()["detail"]) == (401, "Credenciais inválidas")
        assert "set-cookie" not in resposta.headers

    def test_rf15_sem_admin_configurado_ninguem_entra(self, monkeypatch):
        monkeypatch.delenv("ADMIN_EMAIL", raising=False)
        monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
        assert _login(criar_app()).status_code == 401


class TestSessao:
    def test_rf15_me_com_e_sem_sessao(self, app):
        assert _me(app, cabecalho_sessao(app)).json()["email"] == ADMIN_EMAIL_TESTE
        assert _me(app).status_code == 401

    def test_rnf03_cookie_adulterado_e_recusado(self, app):
        cookie = cabecalho_sessao(app)["Cookie"]
        dados, assinatura = cookie.split("=", 1)[1].split(".")
        adulterado = f"hub_sessao={dados[:-2]}xx.{assinatura}"
        assert _me(app, {"Cookie": adulterado}).status_code == 401
        assert _me(app, {"Cookie": "hub_sessao=lixo"}).status_code == 401

    def test_rf15_sessao_vale_em_outra_subida_com_a_mesma_secret_key(self, app):
        cabecalho = cabecalho_sessao(app)
        assert _me(criar_app(), cabecalho).status_code == 200

    def test_rnf03_cookie_de_outra_chave_e_recusado(self, app, monkeypatch):
        cabecalho = cabecalho_sessao(app)
        monkeypatch.setenv("SECRET_KEY", "outra-chave-completamente-diferente")
        assert _me(criar_app(), cabecalho).status_code == 401

    def test_rnf03_sem_secret_key_cada_subida_tem_chave_propria(self, app, monkeypatch):
        monkeypatch.delenv("SECRET_KEY")
        primeira = criar_app()
        assert _me(criar_app(), cabecalho_sessao(primeira)).status_code == 401

    def test_rf15_sessao_expirada_e_recusada(self, app):
        relogio = RelogioFalso()
        _com_relogio(app, relogio)
        cabecalho = cabecalho_sessao(app)

        relogio.agora += 8 * 60 * 60 - 1
        assert _me(app, cabecalho).status_code == 200
        relogio.agora += 1
        assert _me(app, cabecalho).status_code == 401

    def test_rf15_logout_apaga_o_cookie_e_encerra_a_sessao(self, app):
        cabecalho = cabecalho_sessao(app)

        resposta = asyncio.run(_chamar(app, "POST", "/auth/logout", headers=cabecalho))

        assert resposta.status_code == 204
        apagado = resposta.headers["set-cookie"].lower()
        assert 'hub_sessao=""' in apagado and "max-age=0" in apagado and "httponly" in apagado
        assert _me(app, cabecalho).status_code == 401

    def test_rf15_logout_sem_sessao_nao_falha(self, app):
        assert asyncio.run(_chamar(app, "POST", "/auth/logout")).status_code == 204


class TestBloqueio:
    def test_rnf03_cinco_senhas_erradas_bloqueiam_ate_a_certa(self, app):
        relogio = RelogioFalso()
        _com_relogio(app, relogio)
        for _ in range(5):
            assert _login(app, senha="senha-errada-1").status_code == 401

        bloqueado = _login(app)
        assert bloqueado.status_code == 429
        assert bloqueado.headers["retry-after"] == "300"
        assert _login(app, email="outro@hub.test", senha="x" * 8).status_code == 401

        relogio.agora += 300
        assert _login(app).status_code == 200

    def test_rnf03_login_certo_zera_a_contagem(self, app):
        for _ in range(4):
            _login(app, senha="senha-errada-1")
        assert _login(app).status_code == 200
        for _ in range(4):
            _login(app, senha="senha-errada-1")
        assert _login(app).status_code == 200


class TestPecasIsoladas:
    def test_rnf03_token_traz_so_dados_publicos_e_valida(self):
        sessoes = GerenciadorSessoes(b"k" * 32)
        admin = Administrador.novo("ana@hub.test", "senha-forte-1")
        token, sessao = sessoes.criar(admin)

        assert sessoes.validar(token) == sessao
        assert "senha" not in token and admin.senha_hash.valor not in token
        for invalido in (None, "", "a.b.c", "semponto"):
            assert sessoes.validar(invalido) is None

    def test_rf15_encerrar_descarta_revogacoes_ja_expiradas(self):
        relogio = RelogioFalso()
        sessoes = GerenciadorSessoes(b"k" * 32, duracao_segundos=10, relogio=relogio)
        admin = Administrador.novo("ana@hub.test", "senha-forte-1")
        antigo, _ = sessoes.criar(admin)
        sessoes.encerrar(antigo)
        relogio.agora += 11
        novo, _ = sessoes.criar(admin)
        sessoes.encerrar(novo)
        assert len(sessoes._revogadas) == 1

    def test_rnf03_limitador_conta_por_chave(self):
        relogio = RelogioFalso()
        limitador = LimitadorTentativasLogin(maximo_falhas=2, bloqueio_segundos=60, relogio=relogio)
        limitador.registrar_falha("a")
        assert limitador.segundos_restantes("a") == 0
        limitador.registrar_falha("a")
        assert (limitador.segundos_restantes("a"), limitador.segundos_restantes("b")) == (60, 0)
        relogio.agora += 59.5
        assert limitador.segundos_restantes("a") == 1

    def test_rnf03_secret_key_do_ambiente(self):
        assert carregar_segredo({"SECRET_KEY": " abc "}) == b"abc"
        aleatoria = carregar_segredo({})
        assert len(aleatoria) == 32 and aleatoria != carregar_segredo({})


def test_rnf06_openapi_documenta_as_rotas_de_login(app):
    caminhos = app.openapi()["paths"]
    assert {"401", "429"} <= set(caminhos["/auth/login"]["post"]["responses"])
    assert "/auth/logout" in caminhos and "/auth/me" in caminhos
