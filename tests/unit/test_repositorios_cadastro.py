"""Contrato dos repositórios de cadastro em memória, SQLite e PostgreSQL (#113).

Rastreabilidade: RF10 (aplicações), RF11 e RN06 (API Keys), RF15
(administradores), RNF02 (os cadastros sobrevivem a reinícios e deploys) e
RNF03 (só o hash da chave e da senha vai para o banco).
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from src.api.main import criar_app
from src.domain.administrador import Administrador
from src.domain.api_key import ApiKey, ChaveRevogadaErro, PoliticaDaChave
from src.domain.aplicacao import Aplicacao, NomeDeAplicacaoJaExisteErro
from src.infrastructure.banco import administradores, api_keys, criar_engine
from src.infrastructure.repositorio_administradores import (
    AdministradorJaExisteErro,
    RepositorioAdministradoresEmMemoria,
)
from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria
from src.infrastructure.repositorio_cadastros_sql import (
    RepositorioAdministradoresSql,
    RepositorioApiKeysSql,
    RepositorioAplicacoesSql,
)
from tests.conftest import ADMIN_EMAIL_TESTE, cabecalho_sessao

IMPLEMENTACOES = ["memoria", "sqlite", pytest.param("postgres", marks=pytest.mark.postgres)]
EM_MEMORIA = {
    "aplicacoes": RepositorioAplicacoesEmMemoria,
    "chaves": RepositorioApiKeysEmMemoria,
    "administradores": RepositorioAdministradoresEmMemoria,
}
EM_SQL = {
    "aplicacoes": RepositorioAplicacoesSql,
    "chaves": RepositorioApiKeysSql,
    "administradores": RepositorioAdministradoresSql,
}


@pytest.fixture(params=IMPLEMENTACOES)
def repos(request):
    """Os três repositórios de uma implementação, no mesmo banco quando é SQL."""
    if request.param == "memoria":
        return {nome: classe() for nome, classe in EM_MEMORIA.items()}
    engine = request.getfixturevalue(f"engine_{request.param}")
    return {nome: classe(engine) for nome, classe in EM_SQL.items()}


def _chave(aplicacao_id, canais=("discord", "email"), expira_em=None, criada_em=None):
    politica = PoliticaDaChave.criar(canais, 30, expira_em)
    return ApiKey.gerar(aplicacao_id, politica, criada_em)


class TestAplicacoes:
    def test_rf10_salva_busca_e_atualiza_pelo_id(self, repos):
        repo = repos["aplicacoes"]
        loja = Aplicacao.nova("Loja Online", "Pedidos")
        repo.salvar(loja)
        assert repo.buscar_por_id(loja.id) == loja
        assert repo.buscar_por_id("nao-existe") is None

        editada = loja.editar("Loja Online 2", "Pedidos e entregas").desativar()
        repo.salvar(editada)
        assert repo.buscar_por_id(loja.id) == editada
        assert len(repo.listar()) == 1

    def test_rf10_nome_unico_sem_diferenciar_maiusculas(self, repos):
        repo = repos["aplicacoes"]
        repo.salvar(Aplicacao.nova("Loja Online"))
        with pytest.raises(NomeDeAplicacaoJaExisteErro):
            repo.salvar(Aplicacao.nova("LOJA   online"))

    def test_rf10_editar_para_o_nome_de_outra_e_recusado(self, repos):
        repo = repos["aplicacoes"]
        repo.salvar(Aplicacao.nova("Loja Online"))
        rh = Aplicacao.nova("Sistema de RH")
        repo.salvar(rh)
        with pytest.raises(NomeDeAplicacaoJaExisteErro):
            repo.salvar(rh.editar("loja online", ""))
        assert repo.buscar_por_id(rh.id).nome == "Sistema de RH"

    def test_rf10_lista_em_ordem_com_busca_e_status(self, repos):
        repo = repos["aplicacoes"]
        for nome, ativa in [("Sistema de RH", True), ("app legado", False), ("Loja Online", True)]:
            aplicacao = Aplicacao.nova(nome)
            repo.salvar(aplicacao if ativa else aplicacao.desativar())

        assert [a.nome for a in repo.listar()] == ["app legado", "Loja Online", "Sistema de RH"]
        assert [a.nome for a in repo.listar(busca="LOJA")] == ["Loja Online"]
        assert [a.nome for a in repo.listar(ativa=False)] == ["app legado"]
        assert [a.nome for a in repo.listar(busca="a", ativa=True)] == ["Loja Online", "Sistema de RH"]

    def test_rf10_busca_trata_curingas_como_texto(self, repos):
        repo = repos["aplicacoes"]
        repo.salvar(Aplicacao.nova("Loja Online"))
        assert repo.listar(busca="%") == []
        assert repo.listar(busca="_") == []


class TestApiKeys:
    def test_rf11_salva_e_busca_por_id_e_por_hash_com_a_politica(self, repos):
        expira = datetime(2027, 6, 30, 23, 59, 59, tzinfo=timezone.utc)
        gerada = _chave("app-1", canais=("discord",), expira_em=expira)
        repos["chaves"].salvar(gerada.api_key)

        lida = repos["chaves"].buscar_por_hash(gerada.api_key.hash)
        assert lida == gerada.api_key
        assert repos["chaves"].buscar_por_id(gerada.api_key.id) == gerada.api_key
        assert lida.confere(gerada.chave_em_claro)
        assert (lida.politica.canais, lida.politica.expira_em) == (frozenset({"discord"}), expira)
        assert repos["chaves"].buscar_por_hash("hash-que-nao-existe") is None

    def test_rf11_lista_das_mais_novas_para_as_mais_antigas_e_filtra_por_aplicacao(self, repos):
        agora = datetime.now(timezone.utc)
        velha = _chave("app-1", criada_em=agora - timedelta(days=2)).api_key
        nova = _chave("app-1", criada_em=agora).api_key
        outra = _chave("app-2", criada_em=agora - timedelta(days=1)).api_key
        for chave in (velha, outra, nova):
            repos["chaves"].salvar(chave)

        assert [c.id for c in repos["chaves"].listar()] == [nova.id, outra.id, velha.id]
        assert [c.id for c in repos["chaves"].listar(aplicacao_id="app-1")] == [nova.id, velha.id]

    def test_rf11_registrar_uso_atualiza_a_chave(self, repos):
        chave = _chave("app-1").api_key
        repos["chaves"].salvar(chave)
        usada = chave.registrar_uso()
        repos["chaves"].salvar(usada)
        assert repos["chaves"].buscar_por_id(chave.id).ultimo_uso == usada.ultimo_uso

    def test_rn06_revogada_nao_volta_e_a_data_nao_muda(self, repos):
        chave = _chave("app-1").api_key
        revogada = chave.revogar()
        repos["chaves"].salvar(revogada)

        with pytest.raises(ChaveRevogadaErro):
            repos["chaves"].salvar(chave)
        with pytest.raises(ChaveRevogadaErro):
            repos["chaves"].salvar(chave.revogar(revogada.revogada_em + timedelta(hours=1)))
        assert repos["chaves"].buscar_por_id(chave.id).revogada_em == revogada.revogada_em


class TestAdministradores:
    def test_rf15_salva_busca_pelo_email_e_conta(self, repos):
        repo = repos["administradores"]
        assert repo.contar() == 0
        admin = Administrador.novo("Admin@Hub.Test", "senha-de-teste-123")
        repo.salvar(admin)

        lido = repo.buscar_por_email("  ADMIN@hub.test ")
        assert lido is not None and lido.id == admin.id
        assert lido.confere_senha("senha-de-teste-123")
        assert not lido.confere_senha("outra-senha-123")
        assert repo.contar() == 1
        assert repo.buscar_por_email("ninguem@hub.test") is None

    def test_rf15_email_repetido_e_recusado(self, repos):
        repos["administradores"].salvar(Administrador.novo("admin@hub.test", "senha-de-teste-123"))
        with pytest.raises(AdministradorJaExisteErro):
            repos["administradores"].salvar(Administrador.novo("ADMIN@hub.test", "outra-senha-123"))


class TestSoHashNoBanco:
    def test_rnf03_banco_guarda_o_hash_e_nunca_a_chave_ou_a_senha(self, engine_sqlite):
        gerada = _chave("app-1")
        RepositorioApiKeysSql(engine_sqlite).salvar(gerada.api_key)
        RepositorioAdministradoresSql(engine_sqlite).salvar(Administrador.novo("admin@hub.test", "senha-secreta-123"))

        with engine_sqlite.connect() as conexao:
            linhas = [tuple(linha) for tabela in (api_keys, administradores) for linha in conexao.execute(select(tabela))]

        texto = repr(linhas)
        assert gerada.chave_em_claro not in texto
        assert "senha-secreta-123" not in texto


async def _chamar(app, metodo, caminho, **kwargs):
    transporte = ASGITransport(app=app)
    async with AsyncClient(transport=transporte, base_url="https://testserver") as cliente:
        return await cliente.request(metodo, caminho, **kwargs)


class TestCadastrosSobrevivemAoReinicio:
    def test_rnf02_aplicacao_chave_e_admin_continuam_depois_de_reiniciar(
        self, url_sqlite_arquivo, monkeypatch, admin_configurado
    ):
        monkeypatch.setenv("DATABASE_URL", url_sqlite_arquivo)
        primeira = criar_app()
        sessao = cabecalho_sessao(primeira)
        loja = asyncio.run(_chamar(primeira, "POST", "/aplicacoes", headers=sessao, json={"nome": "Loja Online"})).json()
        gerada = asyncio.run(_chamar(primeira, "POST", "/api-keys", headers=sessao,
                                     json={"aplicacao_id": loja["id"], "canais": ["email"]})).json()

        monkeypatch.setenv("ADMIN_PASSWORD", "senha-trocada-depois")  # não recria o admin que já existe
        segunda = criar_app()
        sessao = cabecalho_sessao(segunda)  # a senha original continua valendo
        corpo = {"canal": "email", "destino": "ana@exemplo.com", "conteudo": "Olá", "tipo": "alerta"}

        envio = asyncio.run(_chamar(segunda, "POST", "/notificacoes", headers={"X-API-Key": gerada["chave"]}, json=corpo))
        aplicacoes = asyncio.run(_chamar(segunda, "GET", "/aplicacoes", headers=sessao)).json()

        assert envio.status_code == 202
        assert [(a["nome"], a["chaves_ativas"]) for a in aplicacoes["itens"]] == [("Loja Online", 1)]
        assert segunda.state.administradores.contar() == 1
        assert segunda.state.administradores.buscar_por_email(ADMIN_EMAIL_TESTE) is not None

    def test_rnf02_mesma_engine_para_todos_os_repositorios(self, url_sqlite_arquivo, monkeypatch, admin_configurado):
        monkeypatch.setenv("DATABASE_URL", url_sqlite_arquivo)
        app = criar_app()
        assert criar_engine(url_sqlite_arquivo).url == app.state.engine.url
