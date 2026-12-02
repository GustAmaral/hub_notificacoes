"""Testes do destino do canal Discord (A6).

Rastreabilidade: RF03 (rotear para o destino do canal) e RNF03 (o webhook
é credencial; o Hub não pode ser usado para chamar outros servidores, SSRF).
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from src.adapters.discord_adapter import DiscordAdapter
from src.api.main import criar_app
from tests.conftest import autenticador_com_chaves
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.domain.excecoes import DestinoInvalidoErro, PayloadIncompletoErro
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria

WEBHOOK = "https://discord.com/api/webhooks/123456/token-secreto-a1b2"
CHAVE = "chave-dev"
ADMIN = "segredo"


@pytest.fixture(scope="module")
def adaptador():
    """Uma instância só: cada httpx.Client novo monta um contexto SSL (~0,3 s)."""
    return DiscordAdapter()


class TestValidacaoDoHost:
    @pytest.mark.parametrize(
        "destino",
        [
            WEBHOOK,
            "https://discordapp.com/api/webhooks/123456/token_secreto",
            "https://discord.com/api/v10/webhooks/123456/token-secreto/",
            "https://DISCORD.com/api/webhooks/1/abc",
        ],
    )
    def test_aceita_webhooks_do_discord(self, adaptador, destino):
        adaptador.validar_destino(destino)

    @pytest.mark.parametrize(
        "destino",
        [
            "http://discord.com/api/webhooks/1/abc",
            "http://localhost:8000/api/webhooks/1/abc",
            "https://localhost/api/webhooks/1/abc",
            "https://127.0.0.1/api/webhooks/1/abc",
            "https://10.0.0.5/api/webhooks/1/abc",
            "https://169.254.169.254/latest/meta-data",
            "https://[::1]/api/webhooks/1/abc",
            "https://evil.com/api/webhooks/1/abc",
            "https://discord.com.evil.com/api/webhooks/1/abc",
            "https://evil.com/?u=https://discord.com/api/webhooks/1/abc",
            "https://discord.com:8443/api/webhooks/1/abc",
            "https://discord.com/api/users/@me",
            "ftp://discord.com/api/webhooks/1/abc",
            "discord.com/api/webhooks/1/abc",
            "https://discord.com:abc/api/webhooks/1/abc",
        ],
    )
    def test_recusa_outros_hosts_ips_e_esquemas(self, adaptador, destino):
        with pytest.raises(DestinoInvalidoErro) as erro:
            adaptador.validar_destino(destino)
        assert destino not in str(erro.value)

    def test_destino_invalido_vira_422(self):
        assert issubclass(DestinoInvalidoErro, PayloadIncompletoErro)


class TestDestinoPadrao:
    def test_usa_o_webhook_configurado(self):
        assert DiscordAdapter(webhook_padrao=f"  {WEBHOOK} ").destino_padrao() == WEBHOOK

    def test_sem_configuracao_nao_ha_padrao(self):
        assert DiscordAdapter().destino_padrao() is None
        assert DiscordAdapter(webhook_padrao="  ").destino_padrao() is None

    def test_caso_de_uso_usa_o_padrao_quando_o_destino_falta(self):
        caso_uso = EnviarNotificacao(
            repositorio=RepositorioTentativasEmMemoria(),
            adaptadores={"discord": DiscordAdapter(webhook_padrao=WEBHOOK)},
        )
        entrada = EntradaNotificacao(api_key=CHAVE, canal="discord", destino="", conteudo="Olá", tipo="alerta")

        assert caso_uso.aceitar(entrada).destino == WEBHOOK


@pytest.fixture
def ambiente(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN)
    monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)
    return monkeypatch


async def _chamar(app, metodo, caminho, **kwargs):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(metodo, caminho, **kwargs)


def _enviar(app, corpo):
    return asyncio.run(_chamar(app, "POST", "/notificacoes", json=corpo, headers={"X-API-Key": CHAVE}))


def _historico(app):
    return asyncio.run(_chamar(app, "GET", "/historico", headers={"X-Admin-Token": ADMIN})).json()


class TestEnvioPelaApi:
    CORPO = {"canal": "discord", "conteudo": "Olá", "tipo": "alerta"}

    def test_sem_destino_usa_discord_webhook_url(self, ambiente):
        ambiente.setenv("DISCORD_WEBHOOK_URL", WEBHOOK)
        app = criar_app(autenticador=autenticador_com_chaves(CHAVE))

        resposta = _enviar(app, self.CORPO)

        assert resposta.status_code == 202
        [entrega] = _historico(app)
        assert entrega["destino_mascarado"] == "discord.com/…/a1b2"

    def test_sem_destino_e_sem_variavel_retorna_422(self, ambiente):
        resposta = _enviar(criar_app(autenticador=autenticador_com_chaves(CHAVE)), self.CORPO)

        assert resposta.status_code == 422
        assert "destino" in resposta.json()["detail"]

    @pytest.mark.parametrize(
        "destino",
        ["http://localhost:8000/api/webhooks/1/abc", "https://127.0.0.1/api/webhooks/1/abc", "https://evil.com/x"],
    )
    def test_destino_fora_do_discord_retorna_422_sem_agendar_envio(self, ambiente, destino):
        app = criar_app(autenticador=autenticador_com_chaves(CHAVE))

        resposta = _enviar(app, {**self.CORPO, "destino": destino})

        assert resposta.status_code == 422
        assert destino not in resposta.text
        assert _historico(app) == []

    def test_variavel_com_host_invalido_tambem_e_recusada(self, ambiente):
        ambiente.setenv("DISCORD_WEBHOOK_URL", "http://localhost:9000/api/webhooks/1/abc")

        assert _enviar(criar_app(autenticador=autenticador_com_chaves(CHAVE)), self.CORPO).status_code == 422

    def test_email_continua_exigindo_destino(self, ambiente):
        ambiente.setenv("DISCORD_WEBHOOK_URL", WEBHOOK)
        resposta = _enviar(criar_app(autenticador=autenticador_com_chaves(CHAVE)), {"canal": "email", "conteudo": "Olá", "tipo": "alerta"})

        assert resposta.status_code == 422
