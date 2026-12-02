"""Testes unitários da API HTTP (endpoint POST /notificacoes).

Rastreabilidade: RF01 (receber requisição HTTP unificada autenticada por
API Key), RF02 (validar a API Key) e RNF03 (nenhuma credencial no código).

Usa httpx com ASGITransport para chamar o app FastAPI sem iniciar um
servidor de rede real. Adaptadores falsos evitam dependência de provedores
externos.
"""

import asyncio
import json
import time

from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.application.caso_uso import EnviarNotificacao
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria
from tests.conftest import AdapterFalso, autenticador_com_chaves

CHAVE_VALIDA = "hub_live_chave-valida-de-teste"

PAYLOAD_VALIDO = {
    "canal": "discord",
    "destino": "https://exemplo.com/destino",
    "conteudo": "Olá mundo",
    "tipo": "alerta",
}


def _montar_app(adaptador, repositorio=None):
    caso_uso = EnviarNotificacao(
        repositorio=repositorio if repositorio is not None else RepositorioTentativasEmMemoria(),
        adaptadores={adaptador.canal: adaptador},
    )
    return criar_app(caso_uso=caso_uso, autenticador=autenticador_com_chaves(CHAVE_VALIDA))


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

    def test_falha_do_provedor_nao_muda_o_202_e_vai_para_o_historico(
        self, adapter_falso_falha
    ):
        repositorio = RepositorioTentativasEmMemoria()
        app = _montar_app(adapter_falso_falha, repositorio)
        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 202
        assert resposta.json()["status"] == "aceito"
        [tentativa] = repositorio.listar()
        assert tentativa.status.value == "falhou"


class AdapterLento(AdapterFalso):
    """Provedor que demora: registra quando o envio começa e termina."""

    def __init__(self, eventos, segundos):
        super().__init__(canal="discord")
        self.eventos = eventos
        self.segundos = segundos

    def enviar(self, mensagem_formatada, destino):
        self.eventos.append("envio_inicio")
        time.sleep(self.segundos)
        self.eventos.append("envio_fim")
        return True


async def _post_asgi(app, payload, eventos, repositorio):
    """Chama o app direto pelo protocolo ASGI e anota quando a resposta sai.

    O ASGITransport do httpx só devolve a resposta depois das tarefas em
    segundo plano; aqui o `send` mostra o momento real em que o 202 sai.
    """
    corpo = json.dumps(payload).encode()
    escopo = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": "POST", "scheme": "http", "path": "/notificacoes", "raw_path": b"/notificacoes",
        "query_string": b"", "root_path": "", "client": ("teste", 123), "server": ("testserver", 80),
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(corpo)).encode()),
            (b"x-api-key", CHAVE_VALIDA.encode()),
        ],
    }
    mensagens = [{"type": "http.request", "body": corpo, "more_body": False}]
    resposta = {}

    async def receive():
        return mensagens.pop(0) if mensagens else {"type": "http.disconnect"}

    async def send(mensagem):
        if mensagem["type"] == "http.response.start":
            resposta["status"] = mensagem["status"]
        if mensagem["type"] == "http.response.body" and not mensagem.get("more_body"):
            eventos.append("resposta")
            resposta["segundos"] = time.perf_counter() - inicio
            resposta["tentativas_no_202"] = len(repositorio.listar())

    inicio = time.perf_counter()
    await app(escopo, receive, send)
    return resposta


class TestAceiteAssincrono:
    """RNF01: o 202 sai antes da chamada ao provedor, que roda em segundo plano."""

    def test_resposta_sai_antes_do_fim_do_envio(self):
        eventos = []
        repositorio = RepositorioTentativasEmMemoria()
        app = _montar_app(AdapterLento(eventos, segundos=0.6), repositorio)

        resposta = _run(_post_asgi(app, PAYLOAD_VALIDO, eventos, repositorio))

        assert resposta["status"] == 202
        assert eventos == ["resposta", "envio_inicio", "envio_fim"]
        assert resposta["segundos"] < 0.5

    def test_resultado_e_gravado_no_historico_depois_do_202(self):
        eventos = []
        repositorio = RepositorioTentativasEmMemoria()
        app = _montar_app(AdapterLento(eventos, segundos=0.05), repositorio)

        resposta = _run(_post_asgi(app, PAYLOAD_VALIDO, eventos, repositorio))

        assert resposta["tentativas_no_202"] == 0
        [tentativa] = repositorio.listar()
        assert tentativa.status.value == "entregue"

    def test_requisicao_recusada_nao_agenda_envio(self, adapter_falso_sucesso):
        repositorio = RepositorioTentativasEmMemoria()
        app = _montar_app(adapter_falso_sucesso, repositorio)

        resposta = _run(_post(app, {**PAYLOAD_VALIDO, "canal": "whatsapp"}))

        assert resposta.status_code == 400
        assert adapter_falso_sucesso.enviou is False
        assert repositorio.listar() == []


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


class TestSemChavesNoAmbiente:
    """RNF03: nenhuma chave vem do código nem de variável de ambiente (#73)."""

    def test_rnf03_hub_api_keys_nao_autentica_mais(self, monkeypatch):
        monkeypatch.setenv("HUB_API_KEYS", "chave-do-ambiente")
        app = criar_app()

        assert _run(_post(app, PAYLOAD_VALIDO, api_key="chave-do-ambiente")).status_code == 401

    def test_rnf03_chave_fixa_antiga_nao_e_aceita(self):
        assert _run(_post(criar_app(), PAYLOAD_VALIDO, api_key="chave-valida-exemplo")).status_code == 401


class TestAutenticacaoPelaApiKeyPersistida:
    """#73: 401, 403 (RN02) e 429 com Retry-After no POST /notificacoes."""

    def _app(self, adaptador, **politica):
        autenticador = autenticador_com_chaves(CHAVE_VALIDA, **politica)
        caso_uso = EnviarNotificacao(repositorio=RepositorioTentativasEmMemoria(), adaptadores={adaptador.canal: adaptador})
        return criar_app(caso_uso=caso_uso, autenticador=autenticador), autenticador

    def test_rn02_canal_fora_da_politica_responde_403_sem_enviar(self, adapter_falso_sucesso):
        app, _ = self._app(adapter_falso_sucesso, canais=["email"])

        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 403
        assert "discord" in resposta.json()["detail"]
        assert adapter_falso_sucesso.enviou is False

    def test_rf11_acima_do_limite_responde_429_com_retry_after(self, adapter_falso_sucesso):
        app, _ = self._app(adapter_falso_sucesso, limite=1)

        assert _run(_post(app, PAYLOAD_VALIDO)).status_code == 202
        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 429
        assert 1 <= int(resposta.headers["Retry-After"]) <= 60

    def test_rn06_chave_revogada_responde_401(self, adapter_falso_sucesso):
        app, autenticador = self._app(adapter_falso_sucesso)
        [api_key] = autenticador._chaves.listar()
        autenticador._chaves.salvar(api_key.revogar())

        resposta = _run(_post(app, PAYLOAD_VALIDO))

        assert resposta.status_code == 401
        assert CHAVE_VALIDA not in resposta.text

    def test_rnf03_notificacao_guarda_so_o_prefixo_da_chave(self, adapter_falso_sucesso):
        app, autenticador = self._app(adapter_falso_sucesso)
        aceitas = []
        original = app.state.caso_uso.aceitar
        app.state.caso_uso.aceitar = lambda entrada: aceitas.append(entrada) or original(entrada)

        assert _run(_post(app, PAYLOAD_VALIDO)).status_code == 202

        [api_key] = autenticador._chaves.listar()
        assert aceitas[0].api_key == api_key.prefixo != CHAVE_VALIDA
        assert api_key.ultimo_uso is not None
