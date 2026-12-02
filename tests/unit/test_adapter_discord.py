"""Testes unitários do adaptador Discord.

Rastreabilidade: RF04 (formatação por canal), RF05 (envio ao provedor) e
RF06 (falha registrada na tentativa).

O provedor é simulado com httpx.MockTransport: nenhum teste usa a rede.
"""

import json

import httpx
import pytest

from src.adapters.discord_adapter import TIMEOUT_SEGUNDOS, DiscordAdapter
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.domain.excecoes import EntregaFalhouErro
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria

WEBHOOK = "https://discord.com/api/webhooks/123/token-secreto"


def _adapter(responder):
    """DiscordAdapter cujo cliente httpx responde com a função dada."""
    return DiscordAdapter(cliente=httpx.Client(transport=httpx.MockTransport(responder)))


def _responde(status_code):
    return _adapter(lambda request: httpx.Response(status_code))


def _levanta(erro):
    def responder(request):
        raise erro("simulado", request=request)

    return _adapter(responder)


class TestFormatacao:
    def test_supports_discord(self):
        adapter = DiscordAdapter()
        assert adapter.supports("discord") is True
        assert adapter.supports("email") is False

    def test_formatar_monta_payload_json(self):
        adapter = DiscordAdapter()
        mensagem = adapter.formatar("Olá mundo", "https://discord.com/webhooks/1")
        payload = json.loads(mensagem)
        assert payload["content"] == "Olá mundo"
        assert payload["username"] == "Hub Notificacoes"


class TestEnvioReal:
    """RF05: envio com httpx.post e timeout de 5 s; só 2xx é sucesso."""

    @pytest.mark.parametrize("status_code", [200, 204])
    def test_resposta_2xx_e_sucesso(self, status_code):
        assert _responde(status_code).enviar('{"content": "oi"}', WEBHOOK) is True

    def test_post_vai_para_o_webhook_com_json_e_timeout(self):
        recebidas = []

        def responder(request):
            recebidas.append(request)
            return httpx.Response(204)

        adapter = _adapter(responder)
        adapter.enviar(adapter.formatar("Olá mundo", WEBHOOK), WEBHOOK)

        request = recebidas[0]
        assert request.method == "POST"
        assert str(request.url) == WEBHOOK
        assert request.headers["Content-Type"] == "application/json"
        assert json.loads(request.content)["content"] == "Olá mundo"
        assert request.extensions["timeout"]["read"] == TIMEOUT_SEGUNDOS == 5.0

    def test_429_vira_falha_de_limite_de_taxa(self):
        with pytest.raises(EntregaFalhouErro, match="429"):
            _responde(429).enviar("{}", WEBHOOK)

    @pytest.mark.parametrize("status_code", [400, 404, 500, 503])
    def test_4xx_e_5xx_viram_falha_com_o_status(self, status_code):
        with pytest.raises(EntregaFalhouErro, match=str(status_code)):
            _responde(status_code).enviar("{}", WEBHOOK)

    def test_redirecionamento_nao_e_seguido_e_vira_falha(self):
        adapter = _adapter(lambda request: httpx.Response(302, headers={"Location": "http://127.0.0.1/"}))
        with pytest.raises(EntregaFalhouErro, match="302"):
            adapter.enviar("{}", WEBHOOK)

    def test_timeout_vira_falha(self):
        with pytest.raises(EntregaFalhouErro, match="não respondeu em 5 s"):
            _levanta(httpx.ReadTimeout).enviar("{}", WEBHOOK)

    def test_erro_de_rede_vira_falha(self):
        with pytest.raises(EntregaFalhouErro, match="Falha de rede"):
            _levanta(httpx.ConnectError).enviar("{}", WEBHOOK)

    def test_cliente_padrao_nao_chama_a_rede_nos_testes(self):
        # A fixture _sem_rede do conftest derruba o transporte HTTP real.
        with pytest.raises(EntregaFalhouErro, match="ConnectError"):
            DiscordAdapter().enviar("{}", WEBHOOK)

    @pytest.mark.parametrize("adapter", [_responde(500), _levanta(httpx.ConnectError)])
    def test_mensagem_de_erro_nao_expoe_o_webhook(self, adapter):
        with pytest.raises(EntregaFalhouErro) as erro:
            adapter.enviar("{}", WEBHOOK)
        assert "token-secreto" not in str(erro.value)


class TestFalhaRegistradaNoHistorico:
    """RF06: a falha do Discord fica gravada na tentativa com o motivo."""

    @pytest.mark.parametrize(
        ("adapter", "motivo"),
        [(_responde(429), "429"), (_responde(500), "500"), (_levanta(httpx.ReadTimeout), "não respondeu")],
    )
    def test_falha_do_provedor_registra_tentativa_com_erro(self, adapter, motivo):
        repositorio = RepositorioTentativasEmMemoria()
        caso_uso = EnviarNotificacao(
            repositorio=repositorio,
            adaptadores={"discord": adapter},
            chaves_validas={"chave"},
        )
        entrada = EntradaNotificacao(api_key="chave", canal="discord", destino=WEBHOOK, conteudo="Olá", tipo="alerta")

        saida = caso_uso.executar(entrada)

        tentativa = repositorio.listar()[0]
        assert saida.status == "aceito_com_falha"
        assert tentativa.status.value == "falhou"
        assert motivo in tentativa.erro
