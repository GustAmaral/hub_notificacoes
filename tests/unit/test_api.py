"""Testes unitários da API HTTP (endpoint POST /notificacoes).

Rastreabilidade: RF01 (receber requisição HTTP unificada autenticada por
API Key), RF02 (validar a API Key) e RNF03 (nenhuma credencial no código).

Usa httpx com ASGITransport para chamar o app FastAPI sem iniciar um
servidor de rede real. Adaptadores falsos evitam dependência de provedores
externos.
"""

import asyncio

from httpx import ASGITransport, AsyncClient

from src.api.autenticacao import carregar_chaves_api
from src.api.main import criar_app
from src.application.caso_uso import EnviarNotificacao
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria

CHAVE_VALIDA = "chave-valida"

PAYLOAD_VALIDO = {
    "canal": "discord",
    "destino": "https://exemplo.com/destino",
    "conteudo": "Olá mundo",
    "tipo": "alerta",
}


def _montar_app(adaptador):
    repositorio = RepositorioTentativasEmMemoria()
    caso_uso = EnviarNotificacao(
        repositorio=repositorio,
        adaptadores={adaptador.canal: adaptador},
        chaves_validas={CHAVE_VALIDA},
    )
    return criar_app(caso_uso=caso_uso)


async def _post(app, payload, api_key=CHAVE_VALIDA):
    headers = {} if api_key is None else {"X-API-Key": api_key}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.post("/notificacoes", json=payload, headers=headers)


def _run(coro):
    return asyncio.run(coro)


class TestAPIEnvio:
    def test_requisicao_valida_retorna_202(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 202
        body = resposta.json()
        assert body["status"] == "aceito"
        assert body["notificacao_id"] is not None

    def test_canal_nao_suportado_retorna_400(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, {**PAYLOAD_VALIDO, "canal": "whatsapp"}))

        assert resposta.status_code == 400

    def test_campo_obrigatorio_ausente_retorna_422(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        payload = {k: v for k, v in PAYLOAD_VALIDO.items() if k != "destino"}
        resposta = _run(_post(app, payload))

        assert resposta.status_code == 422

    def test_adaptador_falha_retorna_202_com_status_de_falha(
        self, adapter_falso_falha
    ):
        app = _montar_app(adapter_falso_falha)
        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 202
        body = resposta.json()
        assert body["status"] == "aceito_com_falha"


class TestAutenticacaoPorHeader:
    """RF01/RF02: a API Key vai no header X-API-Key, não no corpo."""

    def test_chave_invalida_retorna_401(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, PAYLOAD_VALIDO, api_key="chave-invalida"))

        assert resposta.status_code == 401

    def test_sem_header_retorna_401(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, PAYLOAD_VALIDO, api_key=None))

        assert resposta.status_code == 401
        assert "X-API-Key" in resposta.json()["detail"]

    def test_header_vazio_retorna_401(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, PAYLOAD_VALIDO, api_key="   "))

        assert resposta.status_code == 401

    def test_chave_no_corpo_nao_autentica(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        payload = {**PAYLOAD_VALIDO, "api_key": CHAVE_VALIDA}
        resposta = _run(_post(app, payload, api_key=None))

        assert resposta.status_code == 401
        assert adapter_falso_sucesso.enviou is False

    def test_autenticacao_vem_antes_da_validacao_do_corpo(self, adapter_falso_sucesso):
        app = _montar_app(adapter_falso_sucesso)
        resposta = _run(_post(app, {"canal": "discord"}, api_key=None))

        assert resposta.status_code == 401

    def test_openapi_documenta_header_e_corpo_sem_api_key(self, adapter_falso_sucesso):
        esquema = _montar_app(adapter_falso_sucesso).openapi()

        seguranca = next(iter(esquema["components"]["securitySchemes"].values()))
        assert (seguranca["type"], seguranca["in"], seguranca["name"]) == ("apiKey", "header", "X-API-Key")
        assert "api_key" not in esquema["components"]["schemas"]["NotificacaoRequest"]["properties"]


class TestChavesPorVariavelDeAmbiente:
    """RNF03: as chaves vêm de HUB_API_KEYS; nenhuma fica fixa no código."""

    def test_chaves_lidas_separadas_por_virgula(self, monkeypatch):
        monkeypatch.setenv("HUB_API_KEYS", "chave-a, chave-b ,,chave-c,")

        assert carregar_chaves_api() == {"chave-a", "chave-b", "chave-c"}

    def test_sem_variavel_nenhuma_chave_e_aceita(self, monkeypatch):
        monkeypatch.delenv("HUB_API_KEYS", raising=False)

        assert carregar_chaves_api() == frozenset()

    def test_app_padrao_aceita_chave_da_variavel(self, monkeypatch):
        monkeypatch.setenv("HUB_API_KEYS", "chave-do-ambiente,outra")
        app = criar_app()

        assert _run(_post(app, PAYLOAD_VALIDO, api_key="outra")).status_code == 202
        assert _run(_post(app, PAYLOAD_VALIDO, api_key="chave-valida")).status_code == 401

    def test_chave_fixa_antiga_nao_e_mais_aceita(self, monkeypatch):
        monkeypatch.delenv("HUB_API_KEYS", raising=False)
        app = criar_app()

        resposta = _run(_post(app, PAYLOAD_VALIDO, api_key="chave-valida-exemplo"))

        assert resposta.status_code == 401
