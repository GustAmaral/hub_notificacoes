"""Testes do cadastro de aplicações: /aplicacoes (UC02, #69).

Rastreabilidade: RF10 (cadastrar, editar e desativar aplicações), RF15
(só com a sessão do administrador) e a regra de E03 (desativar a aplicação
impede o uso das suas chaves).
"""

import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from src.api.main import criar_app
from src.domain.api_key import ApiKey, PoliticaDaChave
from tests.conftest import cabecalho_sessao


@pytest.fixture
def app(admin_configurado):
    return criar_app()


@pytest.fixture
def sessao(app):
    return cabecalho_sessao(app)


def _chamar(app, metodo, caminho, headers=None, **kwargs):
    async def chamar():
        transporte = ASGITransport(app=app)
        async with AsyncClient(transport=transporte, base_url="https://testserver") as cliente:
            return await cliente.request(metodo, caminho, headers=headers or {}, **kwargs)

    return asyncio.run(chamar())


def _criar(app, sessao, nome, descricao="", ativa=True):
    resposta = _chamar(app, "POST", "/aplicacoes", sessao, json={"nome": nome, "descricao": descricao, "ativa": ativa})
    assert resposta.status_code == 201, resposta.text
    return resposta.json()


def _gerar_chave(app, aplicacao_id, revogada=False):
    gerada = ApiKey.gerar(aplicacao_id, PoliticaDaChave.criar(["discord"]))
    chave = gerada.api_key.revogar() if revogada else gerada.api_key
    app.state.api_keys.salvar(chave)


class TestSessao:
    @pytest.mark.parametrize(
        "metodo, caminho",
        [("GET", "/aplicacoes"), ("POST", "/aplicacoes"), ("GET", "/aplicacoes/x"),
         ("PUT", "/aplicacoes/x"), ("POST", "/aplicacoes/x/ativar"), ("POST", "/aplicacoes/x/desativar")],
    )
    def test_rf15_toda_rota_exige_sessao(self, app, metodo, caminho):
        assert _chamar(app, metodo, caminho, json={"nome": "X"}).status_code == 401


class TestCadastro:
    def test_rf10_cria_aplicacao_ativa_sem_chaves(self, app, sessao):
        criada = _criar(app, sessao, "  Loja   Online ", "Pedidos e avisos de entrega")

        assert criada["nome"] == "Loja Online"
        assert criada["descricao"] == "Pedidos e avisos de entrega"
        assert criada["ativa"] is True
        assert criada["chaves_ativas"] == 0
        assert criada["id"] and criada["criada_em"]

    def test_rf10_cria_aplicacao_ja_inativa(self, app, sessao):
        assert _criar(app, sessao, "App Legado", ativa=False)["ativa"] is False

    def test_rf10_nome_repetido_sem_diferenciar_maiusculas_responde_409(self, app, sessao):
        _criar(app, sessao, "Loja Online")
        resposta = _chamar(app, "POST", "/aplicacoes", sessao, json={"nome": "loja online"})
        assert resposta.status_code == 409
        assert "Já existe" in resposta.json()["detail"]

    @pytest.mark.parametrize("corpo", [{"nome": "   "}, {"nome": "x" * 81}, {"nome": "Ok", "descricao": "d" * 501}])
    def test_rf10_campos_invalidos_respondem_422(self, app, sessao, corpo):
        assert _chamar(app, "POST", "/aplicacoes", sessao, json=corpo).status_code == 422

    def test_rf10_sem_nome_responde_422(self, app, sessao):
        assert _chamar(app, "POST", "/aplicacoes", sessao, json={"descricao": "sem nome"}).status_code == 422

    def test_rf10_detalha_uma_aplicacao_e_404_para_id_inexistente(self, app, sessao):
        criada = _criar(app, sessao, "Sistema de RH")
        assert _chamar(app, "GET", f"/aplicacoes/{criada['id']}", sessao).json() == criada
        assert _chamar(app, "GET", "/aplicacoes/nao-existe", sessao).status_code == 404


class TestEdicao:
    def test_rf10_edita_nome_descricao_e_status(self, app, sessao):
        criada = _criar(app, sessao, "Monitoramento")
        corpo = {"nome": "Monitoramento Infra", "descricao": "Alertas", "ativa": False}

        editada = _chamar(app, "PUT", f"/aplicacoes/{criada['id']}", sessao, json=corpo).json()

        assert (editada["nome"], editada["descricao"], editada["ativa"]) == ("Monitoramento Infra", "Alertas", False)
        assert editada["id"] == criada["id"] and editada["criada_em"] == criada["criada_em"]

    def test_rf10_editar_mantendo_o_proprio_nome_e_permitido(self, app, sessao):
        criada = _criar(app, sessao, "Loja Online")
        resposta = _chamar(app, "PUT", f"/aplicacoes/{criada['id']}", sessao, json={"nome": "LOJA ONLINE"})
        assert resposta.status_code == 200

    def test_rf10_editar_para_nome_de_outra_aplicacao_responde_409(self, app, sessao):
        _criar(app, sessao, "Loja Online")
        outra = _criar(app, sessao, "Sistema de RH")
        resposta = _chamar(app, "PUT", f"/aplicacoes/{outra['id']}", sessao, json={"nome": "Loja Online"})
        assert resposta.status_code == 409

    def test_rf10_editar_id_inexistente_responde_404(self, app, sessao):
        assert _chamar(app, "PUT", "/aplicacoes/nao-existe", sessao, json={"nome": "X"}).status_code == 404


class TestAtivacao:
    def test_rf10_desativar_e_ativar(self, app, sessao):
        criada = _criar(app, sessao, "Loja Online")

        desativada = _chamar(app, "POST", f"/aplicacoes/{criada['id']}/desativar", sessao).json()
        ativada = _chamar(app, "POST", f"/aplicacoes/{criada['id']}/ativar", sessao).json()

        assert desativada["ativa"] is False
        assert ativada["ativa"] is True

    def test_rf10_desativar_invalida_as_chaves_sem_revogar(self, app, sessao):
        criada = _criar(app, sessao, "Loja Online")
        _gerar_chave(app, criada["id"])

        _chamar(app, "POST", f"/aplicacoes/{criada['id']}/desativar", sessao)

        aplicacao = app.state.aplicacoes.buscar_por_id(criada["id"])
        assert aplicacao.chaves_validas is False
        assert all(not chave.revogada for chave in app.state.api_keys.listar(criada["id"]))

    def test_rf10_ativar_id_inexistente_responde_404(self, app, sessao):
        assert _chamar(app, "POST", "/aplicacoes/nao-existe/ativar", sessao).status_code == 404


class TestLista:
    @pytest.fixture
    def tres(self, app, sessao):
        loja = _criar(app, sessao, "Loja Online")
        _criar(app, sessao, "Sistema de RH")
        _criar(app, sessao, "App Legado", ativa=False)
        return loja

    def _nomes(self, app, sessao, consulta=""):
        resposta = _chamar(app, "GET", f"/aplicacoes{consulta}", sessao)
        assert resposta.status_code == 200, resposta.text
        return [item["nome"] for item in resposta.json()["itens"]]

    def test_rf10_lista_em_ordem_alfabetica(self, app, sessao, tres):
        assert self._nomes(app, sessao) == ["App Legado", "Loja Online", "Sistema de RH"]

    def test_rf10_filtra_por_trecho_do_nome_sem_diferenciar_maiusculas(self, app, sessao, tres):
        assert self._nomes(app, sessao, "?busca=LOJA") == ["Loja Online"]

    def test_rf10_filtra_por_status(self, app, sessao, tres):
        assert self._nomes(app, sessao, "?status=inativa") == ["App Legado"]
        assert self._nomes(app, sessao, "?status=ativa") == ["Loja Online", "Sistema de RH"]

    def test_rf10_status_invalido_responde_422(self, app, sessao, tres):
        assert _chamar(app, "GET", "/aplicacoes?status=talvez", sessao).status_code == 422

    def test_rf10_pagina_com_total(self, app, sessao, tres):
        corpo = _chamar(app, "GET", "/aplicacoes?pagina=2&por_pagina=2", sessao).json()
        assert [i["nome"] for i in corpo["itens"]] == ["Sistema de RH"]
        assert (corpo["total"], corpo["pagina"], corpo["por_pagina"]) == (3, 2, 2)

    @pytest.mark.parametrize("consulta", ["?pagina=0", "?por_pagina=0", "?por_pagina=101"])
    def test_rf10_paginacao_invalida_responde_422(self, app, sessao, consulta):
        assert _chamar(app, "GET", f"/aplicacoes{consulta}", sessao).status_code == 422

    def test_rf10_conta_so_as_chaves_ativas(self, app, sessao, tres):
        _gerar_chave(app, tres["id"])
        _gerar_chave(app, tres["id"])
        _gerar_chave(app, tres["id"], revogada=True)

        itens = _chamar(app, "GET", "/aplicacoes?busca=loja", sessao).json()["itens"]
        assert itens[0]["chaves_ativas"] == 2
