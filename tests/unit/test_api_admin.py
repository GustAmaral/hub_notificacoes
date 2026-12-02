"""Testes do histórico e das estatísticas reais (A4).

Rastreabilidade: RF13 (histórico de entregas), RF14 (estatísticas),
RF15 (acesso só com a sessão do administrador) e RNF03 (o destino completo
nunca é devolvido).
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.application.mascaramento import mascarar_destino
from src.domain.entidades import Tentativa
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria
from tests.conftest import autenticador_com_chaves, cabecalho_sessao

WEBHOOK = "https://discord.com/api/webhooks/123456/token-secreto-a1b2"


@pytest.fixture(autouse=True)
def _ambiente(admin_configurado):
    """Primeiro administrador para o login; a chave do envio vem de autenticador_com_chaves."""


@pytest.fixture
def repositorio():
    repo = RepositorioTentativasEmMemoria()
    repo.salvar(Tentativa.registrar_sucesso("discord", WEBHOOK, 100.04))
    repo.salvar(Tentativa.registrar_falha("email", "cliente@exemplo.com", 300.0, "SMTP timeout"))
    repo.salvar(Tentativa.registrar_sucesso("discord", WEBHOOK, 200.0))
    return repo


async def _chamar(app, metodo, caminho, **kwargs):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(metodo, caminho, **kwargs)


def _get(app, caminho, logado=True):
    headers = cabecalho_sessao(app) if logado else {}
    return asyncio.run(_chamar(app, "GET", caminho, headers=headers))


class TestHistorico:
    def test_devolve_as_tentativas_do_repositorio_mais_recentes_primeiro(self, repositorio):
        corpo = _get(criar_app(repositorio=repositorio), "/historico").json()

        esperado = [t.id for t in reversed(repositorio.listar())]
        assert [item["id"] for item in corpo] == esperado
        assert set(corpo[0]) == {"id", "canal", "destino_mascarado", "status", "latencia_ms", "erro", "timestamp"}

    def test_filtra_por_canal_status_e_limite(self, repositorio):
        app = criar_app(repositorio=repositorio)

        assert [i["canal"] for i in _get(app, "/historico?canal=email").json()] == ["email"]
        falhas = _get(app, "/historico?status=falhou").json()
        assert [(i["status"], i["erro"]) for i in falhas] == [("falhou", "SMTP timeout")]
        assert len(_get(app, "/historico?canal=discord&status=entregue&limite=1").json()) == 1

    def test_status_desconhecido_retorna_422(self, repositorio):
        assert _get(criar_app(repositorio=repositorio), "/historico?status=perdido").status_code == 422

    def test_destino_completo_nunca_aparece(self, repositorio):
        resposta = _get(criar_app(repositorio=repositorio), "/historico")

        assert "token-secreto" not in resposta.text
        assert "cliente@" not in resposta.text
        mascarados = {i["destino_mascarado"] for i in resposta.json()}
        assert mascarados == {"discord.com/…/a1b2", "c***@exemplo.com"}

    def test_historico_vazio_devolve_lista_vazia(self):
        assert _get(criar_app(repositorio=RepositorioTentativasEmMemoria()), "/historico").json() == []

    def test_sem_token_retorna_401(self, repositorio):
        assert _get(criar_app(repositorio=repositorio), "/historico", logado=False).status_code == 401


class TestEstatisticas:
    def test_calcula_sobre_o_repositorio(self, repositorio):
        corpo = _get(criar_app(repositorio=repositorio), "/estatisticas").json()

        assert corpo == {
            "total": 3,
            "taxa_sucesso": pytest.approx(0.6667),
            "latencia_media_ms": 200.0,
            "latencia_maxima_ms": 300.0,
            "canal_mais_usado": "discord",
            "total_por_canal": {"discord": 2, "email": 1},
        }

    def test_historico_vazio_tem_zeros_e_canal_nulo(self):
        corpo = _get(criar_app(repositorio=RepositorioTentativasEmMemoria()), "/estatisticas").json()

        assert corpo["total"] == 0 and corpo["taxa_sucesso"] == 0 and corpo["latencia_media_ms"] == 0
        assert corpo["canal_mais_usado"] is None and corpo["total_por_canal"] == {}

    def test_sem_token_retorna_401(self, repositorio):
        assert _get(criar_app(repositorio=repositorio), "/estatisticas", logado=False).status_code == 401


class TestRepositorioCompartilhado:
    def test_envio_aparece_no_historico_e_nas_estatisticas(self):
        app = criar_app(autenticador=autenticador_com_chaves("chave-dev"))
        payload = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}

        resposta = asyncio.run(_chamar(app, "POST", "/notificacoes", json=payload, headers={"X-API-Key": "chave-dev"}))

        assert resposta.status_code == 202
        [item] = _get(app, "/historico").json()
        assert (item["canal"], item["destino_mascarado"], item["status"]) == ("email", "a***@exemplo.com", "entregue")
        assert _get(app, "/estatisticas").json()["total"] == 1


class TestMascaramento:
    @pytest.mark.parametrize(
        "destino, esperado",
        [
            (WEBHOOK, "discord.com/…/a1b2"),
            (WEBHOOK + "/?wait=true", "discord.com/…/a1b2"),
            ("cliente@exemplo.com", "c***@exemplo.com"),
            ("destino-exemplo", "…mplo"),
            ("curto", "***"),
            ("", "***"),
        ],
    )
    def test_mascara_o_destino(self, destino, esperado):
        assert mascarar_destino(destino) == esperado
