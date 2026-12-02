"""Testes do limite de requisições por chave (#74), com relógio injetado.

Rastreabilidade: limite por minuto da API Key (#71) e resposta 429 com
Retry-After.
"""

import threading

import pytest

from src.application.limitador import DecisaoDeLimite, LimitadorDeRequisicoes


class RelogioFalso:
    def __init__(self, inicio=1000.0):
        self.agora = inicio

    def __call__(self):
        return self.agora

    def avancar(self, segundos):
        self.agora += segundos


@pytest.fixture
def relogio():
    return RelogioFalso()


@pytest.fixture
def limitador(relogio):
    return LimitadorDeRequisicoes(relogio=relogio)


def test_rf11_aceita_ate_o_limite_e_conta_as_restantes(limitador):
    decisoes = [limitador.consumir("k", 3) for _ in range(3)]
    assert [d.restantes for d in decisoes] == [2, 1, 0]
    assert all(d.permitido and d.retry_after == 0 for d in decisoes)


def test_rf11_acima_do_limite_recusa_com_retry_after(limitador, relogio):
    for _ in range(3):
        limitador.consumir("k", 3)
    relogio.avancar(20)

    decisao = limitador.consumir("k", 3)

    assert decisao == DecisaoDeLimite(permitido=False, restantes=0, retry_after=40)


def test_rf11_recusada_nao_conta_na_janela(limitador, relogio):
    limitador.consumir("k", 1)
    for _ in range(5):
        assert not limitador.consumir("k", 1).permitido
    relogio.avancar(60)
    assert limitador.consumir("k", 1).permitido


def test_rf11_janela_desliza_libera_conforme_as_antigas_saem(limitador, relogio):
    limitador.consumir("k", 2)          # t=0
    relogio.avancar(30)
    limitador.consumir("k", 2)          # t=30
    relogio.avancar(29.5)
    assert not limitador.consumir("k", 2).permitido   # t=59.5: as duas ainda na janela
    relogio.avancar(0.5)
    assert limitador.consumir("k", 2).permitido       # t=60: a de t=0 saiu
    assert not limitador.consumir("k", 2).permitido   # t=60: de novo cheio (t=30 e t=60)


def test_rf11_retry_after_arredonda_para_cima_e_nunca_e_zero(limitador, relogio):
    limitador.consumir("k", 1)
    relogio.avancar(59.2)
    assert limitador.consumir("k", 1).retry_after == 1
    relogio.avancar(0.7)
    assert limitador.consumir("k", 1).retry_after == 1


def test_rf11_cada_chave_tem_o_proprio_contador(limitador):
    assert limitador.consumir("a", 1).permitido
    assert not limitador.consumir("a", 1).permitido
    assert limitador.consumir("b", 1).permitido


def test_rf11_limite_maior_vale_na_hora(limitador):
    limitador.consumir("k", 1)
    assert not limitador.consumir("k", 1).permitido
    assert limitador.consumir("k", 5).permitido  # limite da chave aumentado


def test_rf11_esquecer_zera_a_chave(limitador):
    limitador.consumir("k", 1)
    limitador.esquecer("k")
    limitador.esquecer("nunca-usada")
    assert limitador.consumir("k", 1).permitido


@pytest.mark.parametrize("limite", [0, -1])
def test_rf11_limite_invalido(limitador, limite):
    with pytest.raises(ValueError):
        limitador.consumir("k", limite)


def test_rf11_janela_invalida():
    with pytest.raises(ValueError):
        LimitadorDeRequisicoes(janela_segundos=0)


def test_rf11_usa_relogio_monotonico_por_padrao():
    assert LimitadorDeRequisicoes().consumir("k", 1).permitido


def test_rf11_concorrencia_nao_passa_do_limite(relogio):
    limitador = LimitadorDeRequisicoes(relogio=relogio)
    aceitas = []

    def disparar():
        for _ in range(50):
            if limitador.consumir("k", 100).permitido:
                aceitas.append(1)

    threads = [threading.Thread(target=disparar) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(aceitas) == 100
