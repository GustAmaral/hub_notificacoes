"""Testes da entidade Aplicacao e do repositório de aplicações (#68).

Rastreabilidade: RF10 (cadastro de aplicações cliente) e a regra
"desativar a aplicação invalida todas as suas chaves".
"""

import dataclasses

import pytest

from src.domain.aplicacao import TAMANHO_MAXIMO_DESCRICAO, TAMANHO_MAXIMO_NOME, Aplicacao, NomeDeAplicacaoJaExisteErro
from src.domain.excecoes import HubNotificacoesErro
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria


class TestAplicacao:
    def test_rf10_nova_comeca_ativa_com_nome_e_descricao_limpos(self):
        app = Aplicacao.nova("  Loja   Virtual ", "  Pedidos e entregas  ")
        assert app.nome == "Loja Virtual"
        assert app.descricao == "Pedidos e entregas"
        assert app.ativa is True and app.chaves_validas is True
        assert app.id and app.criada_em

    @pytest.mark.parametrize("nome", ["", "   ", None, "x" * (TAMANHO_MAXIMO_NOME + 1)])
    def test_rf10_nome_vazio_ou_longo_e_recusado(self, nome):
        with pytest.raises(ValueError, match="nome"):
            Aplicacao.nova(nome)

    def test_rf10_descricao_longa_e_recusada(self):
        with pytest.raises(ValueError, match="descrição"):
            Aplicacao.nova("Loja", "x" * (TAMANHO_MAXIMO_DESCRICAO + 1))

    def test_rf10_desativar_invalida_as_chaves_e_reativar_devolve(self):
        app = Aplicacao.nova("Loja")
        inativa = app.desativar()
        assert inativa.ativa is False and inativa.chaves_validas is False
        assert inativa.ativar().chaves_validas is True
        assert app.ativa is True  # a original não muda

    def test_rf10_editar_valida_e_preserva_id_status_e_data(self):
        app = Aplicacao.nova("Loja").desativar()
        editada = app.editar(" Loja  2 ", "nova descrição")
        assert (editada.id, editada.ativa, editada.criada_em) == (app.id, False, app.criada_em)
        assert (editada.nome, editada.descricao) == ("Loja 2", "nova descrição")
        with pytest.raises(ValueError):
            app.editar("", "x")

    def test_rf10_e_imutavel(self):
        with pytest.raises(dataclasses.FrozenInstanceError):
            Aplicacao.nova("Loja").ativa = False

    def test_rf10_erro_de_nome_repetido_e_erro_de_dominio(self):
        assert issubclass(NomeDeAplicacaoJaExisteErro, HubNotificacoesErro)


class TestRepositorioAplicacoes:
    def test_rf10_salva_e_busca_por_id(self):
        repositorio = RepositorioAplicacoesEmMemoria()
        app = Aplicacao.nova("Loja")
        repositorio.salvar(app)
        assert repositorio.buscar_por_id(app.id) == app
        assert repositorio.buscar_por_id("inexistente") is None

    @pytest.mark.parametrize("repetido", ["Loja", "loja", "  LOJA ", "Loja"])
    def test_rf10_nome_duplicado_e_rejeitado_sem_diferenciar_maiusculas(self, repetido):
        repositorio = RepositorioAplicacoesEmMemoria()
        repositorio.salvar(Aplicacao.nova("Loja"))
        with pytest.raises(NomeDeAplicacaoJaExisteErro):
            repositorio.salvar(Aplicacao.nova(repetido))

    def test_rf10_salvar_de_novo_atualiza_sem_acusar_duplicado(self):
        repositorio = RepositorioAplicacoesEmMemoria()
        app = Aplicacao.nova("Loja")
        repositorio.salvar(app)
        repositorio.salvar(app.desativar())
        repositorio.salvar(app.editar("LOJA", "mesmo nome, outra caixa"))
        assert len(repositorio.listar()) == 1

    def test_rf10_editar_para_nome_de_outra_e_rejeitado(self):
        repositorio = RepositorioAplicacoesEmMemoria()
        loja, blog = Aplicacao.nova("Loja"), Aplicacao.nova("Blog")
        repositorio.salvar(loja)
        repositorio.salvar(blog)
        with pytest.raises(NomeDeAplicacaoJaExisteErro):
            repositorio.salvar(blog.editar("loja", ""))
        assert repositorio.buscar_por_id(blog.id).nome == "Blog"

    def test_rf10_lista_em_ordem_alfabetica_com_busca_e_status(self):
        repositorio = RepositorioAplicacoesEmMemoria()
        for app in (Aplicacao.nova("Loja Virtual"), Aplicacao.nova("blog"), Aplicacao.nova("Loja Física").desativar()):
            repositorio.salvar(app)

        assert [a.nome for a in repositorio.listar()] == ["blog", "Loja Física", "Loja Virtual"]
        assert [a.nome for a in repositorio.listar(busca="LOJA")] == ["Loja Física", "Loja Virtual"]
        assert [a.nome for a in repositorio.listar(ativa=True)] == ["blog", "Loja Virtual"]
        assert [a.nome for a in repositorio.listar(busca="loja", ativa=False)] == ["Loja Física"]
        assert repositorio.listar(busca="nada") == []
