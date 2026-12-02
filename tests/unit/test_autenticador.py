"""Testes do AutenticadorDeChaves (#73): POST /notificacoes pela ApiKey persistida.

Rastreabilidade (F1): RF02 (validar a API Key e a política), RF11 (limite
de taxa da chave), RN01 (só chave ativa), RN02 (só canais permitidos, 403),
RN06 (revogada não volta) e RNF03 (chave só como hash).
"""

from datetime import datetime, timedelta, timezone

import pytest

from src.application.autenticador import AutenticadorDeChaves, LimiteExcedidoErro
from src.application.limitador import LimitadorDeRequisicoes
from src.domain.api_key import ApiKey, PoliticaDaChave
from src.domain.aplicacao import Aplicacao
from src.domain.excecoes import CanalNaoPermitidoErro, ChaveInvalidaErro
from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria

AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


class Cenario:
    """Uma aplicação ativa com uma chave gerada; relógio e limitador controlados."""

    def __init__(self, canais=("discord", "email"), limite=60, expira_em=None):
        self.agora = AGORA
        self.segundos = 1000.0
        self.aplicacoes = RepositorioAplicacoesEmMemoria()
        self.chaves = RepositorioApiKeysEmMemoria()
        self.aplicacao = Aplicacao.nova("Loja Online")
        self.aplicacoes.salvar(self.aplicacao)
        gerada = ApiKey.gerar(self.aplicacao.id, PoliticaDaChave.criar(canais, limite, expira_em), AGORA)
        self.chave, self.api_key = gerada.chave_em_claro, gerada.api_key
        self.chaves.salvar(self.api_key)
        self.autenticador = AutenticadorDeChaves(
            chaves=self.chaves, aplicacoes=self.aplicacoes,
            limitador=LimitadorDeRequisicoes(relogio=lambda: self.segundos), relogio=lambda: self.agora,
        )

    def autenticar(self, canal="discord", chave=None):
        return self.autenticador.autenticar(self.chave if chave is None else chave, canal)


def test_rf02_chave_valida_autentica_e_registra_o_ultimo_uso():
    cenario = Cenario()
    cenario.agora = AGORA + timedelta(minutes=5)

    api_key = cenario.autenticar()

    assert api_key.id == cenario.api_key.id
    assert cenario.chaves.buscar_por_id(api_key.id).ultimo_uso == AGORA + timedelta(minutes=5)


@pytest.mark.parametrize("chave", ["hub_live_inexistente", "", "   "])
def test_rn01_chave_inexistente_e_recusada(chave):
    with pytest.raises(ChaveInvalidaErro):
        Cenario().autenticar(chave=chave)


def test_rn06_chave_revogada_e_recusada():
    cenario = Cenario()
    cenario.chaves.salvar(cenario.api_key.revogar(AGORA))
    with pytest.raises(ChaveInvalidaErro):
        cenario.autenticar()


def test_rn01_chave_expirada_e_recusada():
    cenario = Cenario(expira_em=AGORA + timedelta(days=1))
    cenario.autenticar()
    cenario.agora = AGORA + timedelta(days=1)
    with pytest.raises(ChaveInvalidaErro):
        cenario.autenticar()


def test_rn01_aplicacao_desativada_invalida_a_chave_e_reativar_devolve():
    cenario = Cenario()
    cenario.aplicacoes.salvar(cenario.aplicacao.desativar())
    with pytest.raises(ChaveInvalidaErro):
        cenario.autenticar()
    cenario.aplicacoes.salvar(cenario.aplicacao.ativar())
    assert cenario.autenticar().id == cenario.api_key.id


def test_rn01_chave_de_aplicacao_inexistente_e_recusada():
    cenario = Cenario()
    cenario.aplicacoes = RepositorioAplicacoesEmMemoria()
    cenario.autenticador = AutenticadorDeChaves(
        chaves=cenario.chaves, aplicacoes=cenario.aplicacoes, limitador=LimitadorDeRequisicoes()
    )
    with pytest.raises(ChaveInvalidaErro):
        cenario.autenticar()


def test_rn02_canal_fora_da_politica_e_proibido():
    cenario = Cenario(canais=["email"])
    with pytest.raises(CanalNaoPermitidoErro, match="discord"):
        cenario.autenticar(canal="discord")
    assert cenario.autenticar(canal=" EMAIL ").id == cenario.api_key.id


def test_rn02_canal_que_o_hub_nao_suporta_fica_para_o_caso_de_uso():
    assert Cenario(canais=["email"]).autenticar(canal="whatsapp")  # o caso de uso responde 400


def test_rf11_acima_do_limite_da_chave_pede_para_esperar():
    cenario = Cenario(limite=2)
    cenario.autenticar()
    cenario.segundos += 15
    cenario.autenticar()

    with pytest.raises(LimiteExcedidoErro) as erro:
        cenario.autenticar()

    assert erro.value.retry_after == 45
    cenario.segundos += 45
    assert cenario.autenticar()


def test_rf11_requisicao_recusada_nao_registra_uso():
    cenario = Cenario(canais=["email"])
    with pytest.raises(CanalNaoPermitidoErro):
        cenario.autenticar(canal="discord")
    assert cenario.chaves.buscar_por_id(cenario.api_key.id).ultimo_uso is None


def test_rnf03_mensagem_de_erro_nao_repete_a_chave():
    cenario = Cenario()
    with pytest.raises(ChaveInvalidaErro) as erro:
        cenario.autenticar(chave="hub_live_segredo-que-nao-pode-vazar")
    assert "segredo-que-nao-pode-vazar" not in str(erro.value)
