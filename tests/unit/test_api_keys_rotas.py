"""Testes das rotas de API Keys: /api-keys (UC03, #72).

Rastreabilidade: RF11 (gerar, listar e revogar chaves com política de
acesso), RN06 (a chave em claro só aparece uma vez e a revogação é
definitiva), RNF03 (o hash nunca sai da API) e RF15 (só com sessão).
"""

import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.application.gestao_api_keys import GestaoApiKeys
from src.domain.api_key import PREFIXO, hash_da_chave
from src.domain.aplicacao import Aplicacao
from tests.conftest import cabecalho_sessao

AMANHA = (date.today() + timedelta(days=1)).isoformat()


@pytest.fixture
def app(admin_configurado):
    return criar_app()


@pytest.fixture
def sessao(app):
    return cabecalho_sessao(app)


def _aplicacao(app, nome="Loja Online", ativa=True):
    aplicacao = Aplicacao.nova(nome)
    aplicacao = aplicacao if ativa else aplicacao.desativar()
    app.state.aplicacoes.salvar(aplicacao)
    return aplicacao


def _chamar(app, metodo, caminho, headers=None, **kwargs):
    async def chamar():
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="https://testserver") as cliente:
            return await cliente.request(metodo, caminho, headers=headers or {}, **kwargs)

    return asyncio.run(chamar())


def _gerar(app, sessao, aplicacao_id, **extra):
    corpo = {"aplicacao_id": aplicacao_id, "canais": ["discord", "email"], **extra}
    return _chamar(app, "POST", "/api-keys", sessao, json=corpo)


class TestSessao:
    @pytest.mark.parametrize("metodo, caminho", [("GET", "/api-keys"), ("POST", "/api-keys"),
                                                 ("POST", "/api-keys/x/revogar")])
    def test_rf15_toda_rota_exige_sessao(self, app, metodo, caminho):
        assert _chamar(app, metodo, caminho, json={}).status_code == 401


class TestGerar:
    def test_rf11_gera_chave_com_politica_e_mostra_a_chave_em_claro(self, app, sessao):
        loja = _aplicacao(app)

        resposta = _gerar(app, sessao, loja.id, limite_por_minuto=30, expira_em=AMANHA)

        assert resposta.status_code == 201, resposta.text
        corpo = resposta.json()
        assert corpo["chave"].startswith(PREFIXO)
        assert corpo["chave"].startswith(corpo["prefixo"])
        assert (corpo["aplicacao_id"], corpo["aplicacao_nome"], corpo["status"]) == (loja.id, "Loja Online", "ativa")
        assert (corpo["canais"], corpo["limite_por_minuto"]) == (["discord", "email"], 30)
        assert corpo["expira_em"].startswith(f"{AMANHA}T23:59:59")
        assert corpo["ultimo_uso"] is None and corpo["revogada_em"] is None

    def test_rnf03_guarda_so_o_hash_e_nao_deixa_a_resposta_em_cache(self, app, sessao):
        resposta = _gerar(app, sessao, _aplicacao(app).id)
        guardada = app.state.api_keys.buscar_por_hash(hash_da_chave(resposta.json()["chave"]))

        assert guardada is not None and guardada.id == resposta.json()["id"]
        assert "hash" not in resposta.json()
        assert resposta.headers["cache-control"] == "no-store"

    def test_rf11_limite_padrao_e_sem_expiracao(self, app, sessao):
        corpo = _gerar(app, sessao, _aplicacao(app).id).json()
        assert (corpo["limite_por_minuto"], corpo["expira_em"]) == (60, None)

    def test_rf11_aplicacao_inexistente_responde_404(self, app, sessao):
        assert _gerar(app, sessao, "nao-existe").status_code == 404

    def test_rf11_aplicacao_inativa_responde_409(self, app, sessao):
        assert _gerar(app, sessao, _aplicacao(app, ativa=False).id).status_code == 409

    @pytest.mark.parametrize(
        "extra",
        [{"canais": []}, {"canais": ["whatsapp"]}, {"limite_por_minuto": 0},
         {"expira_em": "2000-01-01"}, {"expira_em": "amanhã"}],
    )
    def test_rf11_politica_invalida_responde_422(self, app, sessao, extra):
        assert _gerar(app, sessao, _aplicacao(app).id, **extra).status_code == 422


class TestListar:
    def test_rn06_lista_nunca_mostra_a_chave_em_claro_nem_o_hash(self, app, sessao):
        _gerar(app, sessao, _aplicacao(app).id)

        itens = _chamar(app, "GET", "/api-keys", sessao).json()

        assert len(itens) == 1
        assert "chave" not in itens[0] and "hash" not in itens[0]

    def test_rf11_filtra_por_aplicacao_e_por_status(self, app, sessao):
        loja, rh = _aplicacao(app), _aplicacao(app, "Sistema de RH")
        primeira = _gerar(app, sessao, loja.id).json()
        _gerar(app, sessao, loja.id)
        _gerar(app, sessao, rh.id)
        _chamar(app, "POST", f"/api-keys/{primeira['id']}/revogar", sessao)

        def contar(consulta):
            return len(_chamar(app, "GET", f"/api-keys{consulta}", sessao).json())

        assert contar("") == 3
        assert contar(f"?aplicacao_id={loja.id}") == 2
        assert contar("?status=revogada") == 1
        assert contar(f"?aplicacao_id={loja.id}&status=ativa") == 1

    def test_rf11_status_invalido_responde_422(self, app, sessao):
        assert _chamar(app, "GET", "/api-keys?status=talvez", sessao).status_code == 422

    def test_rf11_chave_vencida_aparece_como_expirada(self, app, sessao):
        loja = _aplicacao(app)
        _gerar(app, sessao, loja.id, expira_em=AMANHA)
        daqui_a_dois_dias = datetime.now(timezone.utc) + timedelta(days=2)
        app.state.gestao_api_keys = GestaoApiKeys(app.state.api_keys, app.state.aplicacoes,
                                                  relogio=lambda: daqui_a_dois_dias)

        itens = _chamar(app, "GET", "/api-keys?status=expirada", sessao).json()

        assert [item["status"] for item in itens] == ["expirada"]


class TestRevogar:
    def test_rn06_revoga_e_a_chave_deixa_de_autenticar(self, app, sessao):
        gerada = _gerar(app, sessao, _aplicacao(app).id).json()

        revogada = _chamar(app, "POST", f"/api-keys/{gerada['id']}/revogar", sessao)

        assert revogada.status_code == 200
        assert revogada.json()["status"] == "revogada" and revogada.json()["revogada_em"]
        guardada = app.state.api_keys.buscar_por_id(gerada["id"])
        assert guardada.pode_autenticar() is False

    def test_rn06_revogar_de_novo_mantem_a_primeira_data(self, app, sessao):
        gerada = _gerar(app, sessao, _aplicacao(app).id).json()
        caminho = f"/api-keys/{gerada['id']}/revogar"

        primeira = _chamar(app, "POST", caminho, sessao).json()["revogada_em"]
        segunda = _chamar(app, "POST", caminho, sessao).json()["revogada_em"]

        assert primeira == segunda

    def test_rf11_revogar_id_inexistente_responde_404(self, app, sessao):
        assert _chamar(app, "POST", "/api-keys/nao-existe/revogar", sessao).status_code == 404

    def test_rf11_contagem_de_chaves_ativas_da_aplicacao_acompanha_a_revogacao(self, app, sessao):
        loja = _aplicacao(app)
        gerada = _gerar(app, sessao, loja.id).json()
        _gerar(app, sessao, loja.id)

        _chamar(app, "POST", f"/api-keys/{gerada['id']}/revogar", sessao)

        assert _chamar(app, "GET", f"/aplicacoes/{loja.id}", sessao).json()["chaves_ativas"] == 1


class TestChaveGeradaAutenticaOEnvio:
    """#73 com #72: a chave gerada no painel autentica o POST /notificacoes (mesmos repositórios)."""

    CORPO = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}

    def _enviar(self, app, chave, corpo=None):
        return _chamar(app, "POST", "/notificacoes", {"X-API-Key": chave}, json=corpo or self.CORPO)

    def test_rf01_chave_gerada_no_painel_envia_e_registra_o_uso(self, app, sessao):
        gerada = _gerar(app, sessao, _aplicacao(app).id).json()

        assert self._enviar(app, gerada["chave"]).status_code == 202
        listada = _chamar(app, "GET", "/api-keys", sessao).json()[0]
        assert listada["ultimo_uso"] is not None

    def test_rn06_chave_revogada_no_painel_para_de_enviar_sem_ecoar_a_chave(self, app, sessao):
        gerada = _gerar(app, sessao, _aplicacao(app).id).json()
        _chamar(app, "POST", f"/api-keys/{gerada['id']}/revogar", sessao)

        resposta = self._enviar(app, gerada["chave"])

        assert resposta.status_code == 401
        assert gerada["chave"] not in resposta.text

    def test_rf10_desativar_a_aplicacao_no_painel_bloqueia_a_chave(self, app, sessao):
        loja = _aplicacao(app)
        gerada = _gerar(app, sessao, loja.id).json()
        _chamar(app, "POST", f"/aplicacoes/{loja.id}/desativar", sessao)

        assert self._enviar(app, gerada["chave"]).status_code == 401

    def test_rn02_canal_fora_da_politica_da_chave_responde_403(self, app, sessao):
        gerada = _chamar(app, "POST", "/api-keys", sessao,
                         json={"aplicacao_id": _aplicacao(app).id, "canais": ["discord"]}).json()

        assert self._enviar(app, gerada["chave"]).status_code == 403
