"""Testes da máquina de estados da Entrega (#76), um por transição.

Rastreabilidade (F1): UC01 (enviar), UC05 (reenviar manualmente), UC06
(reenviar automaticamente), UC09 (cancelar), RN03 (máximo de tentativas
automáticas), RN04 (Entregue, Rejeitada ou Cancelada não reenvia) e RN05
(em FalhaDefinitiva só reenvio manual). Referência: figura 4 do F1
(04_estados_notificacao.puml), que vale para cada Entrega (F1, seção 6).
"""

import dataclasses
from datetime import datetime, timedelta, timezone

import pytest

from src.domain.entrega import ESTADOS_FINAIS, TRANSICOES, Entrega, EstadoEntrega, TransicaoInvalidaErro
from src.domain.excecoes import HubNotificacoesErro
from src.domain.value_objects import Rota

E = EstadoEntrega
AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
ANTES, DEPOIS = AGORA - timedelta(minutes=1), AGORA + timedelta(minutes=1)
MAXIMO = 3


def _nova():
    return Entrega.nova("notif-1", Rota(canal="email", destino="ana@exemplo.com"))


def _em(estado):
    """Leva uma entrega nova até `estado` só por caminhos válidos."""
    caminhos = {
        E.RECEBIDA: lambda e: e,
        E.ENFILEIRADA: lambda e: e.aceitar(),
        E.REJEITADA: lambda e: e.rejeitar("payload inválido"),
        E.EM_ENVIO: lambda e: e.aceitar().despachar(AGORA),
        E.ENTREGUE: lambda e: e.aceitar().despachar(AGORA).confirmar_entrega(),
        E.FALHOU: lambda e: e.aceitar().despachar(AGORA).registrar_falha("SMTP timeout"),
        E.REAGENDADA: lambda e: _em(E.FALHOU).reagendar(MAXIMO, ANTES),
        E.FALHA_DEFINITIVA: lambda e: _esgotada(),
        E.CANCELADA: lambda e: e.aceitar().cancelar(),
    }
    return caminhos[estado](_nova())


def _esgotada():
    entrega = _nova().aceitar()
    for _ in range(MAXIMO - 1):
        entrega = entrega.despachar(AGORA).registrar_falha("erro").reagendar(MAXIMO, ANTES)
    return entrega.despachar(AGORA).registrar_falha("erro").reagendar(MAXIMO, ANTES)


ACOES = {
    "aceitar": lambda e: e.aceitar(),
    "rejeitar": lambda e: e.rejeitar("chave inválida"),
    "despachar": lambda e: e.despachar(AGORA),
    "confirmar_entrega": lambda e: e.confirmar_entrega(),
    "registrar_falha": lambda e: e.registrar_falha("HTTP 500"),
    "reagendar": lambda e: e.reagendar(MAXIMO, DEPOIS),
    "reenviar_manualmente": lambda e: e.reenviar_manualmente(DEPOIS),
    "cancelar": lambda e: e.cancelar(),
}

# (estado de origem, ação) → estado de destino, exatamente como no F1.
VALIDAS = {
    (E.RECEBIDA, "aceitar"): E.ENFILEIRADA,
    (E.RECEBIDA, "rejeitar"): E.REJEITADA,
    (E.ENFILEIRADA, "despachar"): E.EM_ENVIO,
    (E.ENFILEIRADA, "cancelar"): E.CANCELADA,
    (E.EM_ENVIO, "confirmar_entrega"): E.ENTREGUE,
    (E.EM_ENVIO, "registrar_falha"): E.FALHOU,
    (E.FALHOU, "reagendar"): E.REAGENDADA,
    (E.FALHOU, "reenviar_manualmente"): E.REAGENDADA,
    (E.FALHA_DEFINITIVA, "reenviar_manualmente"): E.REAGENDADA,
    (E.FALHA_DEFINITIVA, "cancelar"): E.CANCELADA,
    (E.REAGENDADA, "despachar"): E.EM_ENVIO,
    (E.REAGENDADA, "cancelar"): E.CANCELADA,
}
INVALIDAS = [(estado, acao) for estado in E for acao in ACOES if (estado, acao) not in VALIDAS]


def _id(par):
    return f"{par[0].value}-{par[1]}"


@pytest.mark.parametrize(("origem", "acao"), list(VALIDAS), ids=[_id(p) for p in VALIDAS])
def test_uc01_transicao_valida_leva_ao_estado_do_f1(origem, acao):
    entrega = _em(origem)
    seguinte = ACOES[acao](entrega)
    assert seguinte.estado == VALIDAS[(origem, acao)]
    assert entrega.estado == origem  # imutável: a original não muda


@pytest.mark.parametrize(("origem", "acao"), INVALIDAS, ids=[_id(p) for p in INVALIDAS])
def test_uc01_transicao_fora_do_f1_lanca_erro(origem, acao):
    with pytest.raises(TransicaoInvalidaErro):
        ACOES[acao](_em(origem))


def test_uc01_tabela_cobre_os_nove_estados_e_bate_com_as_acoes():
    assert set(TRANSICOES) == set(E)
    destinos = {(origem, destino) for (origem, _), destino in VALIDAS.items()}
    destinos.add((E.FALHOU, E.FALHA_DEFINITIVA))  # reagendar com tentativas = máximo (guarda do F1)
    assert destinos == {(o, d) for o, ds in TRANSICOES.items() for d in ds}


def test_uc01_nova_comeca_recebida_sem_tentativas():
    entrega = _nova()
    assert (entrega.estado, entrega.tentativas, entrega.ultimo_erro) == (E.RECEBIDA, 0, None)
    assert entrega.rota.canal == "email" and entrega.id


def test_uc01_cada_despacho_conta_uma_tentativa_e_falha_guarda_o_erro():
    entrega = _em(E.FALHOU)
    assert entrega.tentativas == 1 and entrega.ultimo_erro == "SMTP timeout"
    assert entrega.reagendar(MAXIMO, ANTES).despachar(AGORA).tentativas == 2
    assert _em(E.ENTREGUE).ultimo_erro is None


def test_rn03_reagenda_enquanto_ha_tentativas_e_esgota_no_maximo():
    entrega = _em(E.FALHOU)
    reagendada = entrega.reagendar(MAXIMO, DEPOIS)
    assert reagendada.estado == E.REAGENDADA and reagendada.proxima_tentativa_em == DEPOIS
    assert entrega.reagendar(1, DEPOIS).estado == E.FALHA_DEFINITIVA  # 1 tentativa feita, máximo 1
    esgotada = _esgotada()
    assert esgotada.estado == E.FALHA_DEFINITIVA and esgotada.tentativas == MAXIMO
    assert esgotada.proxima_tentativa_em is None


def test_uc06_reagendada_so_despacha_no_horario_de_reenvio():
    reagendada = _em(E.FALHOU).reagendar(MAXIMO, AGORA)
    with pytest.raises(TransicaoInvalidaErro, match="horário"):
        reagendada.despachar(ANTES)
    despachada = reagendada.despachar(AGORA)
    assert despachada.estado == E.EM_ENVIO and despachada.proxima_tentativa_em is None


@pytest.mark.parametrize("final", sorted(ESTADOS_FINAIS, key=lambda e: e.value))
def test_rn04_estado_final_nao_reenvia_nem_muda(final):
    entrega = _em(final)
    assert entrega.final and not entrega.pendente
    for acao in ACOES.values():
        with pytest.raises(TransicaoInvalidaErro):
            acao(entrega)


def test_rn05_falha_definitiva_nao_sai_pelo_reenvio_automatico():
    esgotada = _esgotada()
    with pytest.raises(TransicaoInvalidaErro, match="RN05|Falhou"):
        esgotada.reagendar(MAXIMO + 10, DEPOIS)
    with pytest.raises(TransicaoInvalidaErro):
        esgotada.despachar(AGORA)


def test_uc05_rn05_reenvio_manual_da_mais_uma_chance_e_esgota_de_novo():
    reenviada = _esgotada().reenviar_manualmente(AGORA)
    assert reenviada.estado == E.REAGENDADA and reenviada.proxima_tentativa_em == AGORA
    falhou_de_novo = reenviada.despachar(AGORA).registrar_falha("ainda fora do ar")
    assert falhou_de_novo.tentativas == MAXIMO + 1
    assert falhou_de_novo.reagendar(MAXIMO, DEPOIS).estado == E.FALHA_DEFINITIVA


@pytest.mark.parametrize("origem", [E.ENFILEIRADA, E.REAGENDADA, E.FALHA_DEFINITIVA], ids=lambda e: e.value)
def test_uc09_cancela_entregas_ainda_nao_entregues(origem):
    cancelada = _em(origem).cancelar()
    assert cancelada.estado == E.CANCELADA and cancelada.final
    assert cancelada.proxima_tentativa_em is None


def test_uc05_pendentes_sao_falhou_reagendada_e_falha_definitiva():
    pendentes = {estado for estado in E if _em(estado).pendente}
    assert pendentes == {E.FALHOU, E.REAGENDADA, E.FALHA_DEFINITIVA}


def test_rn03_horarios_precisam_de_fuso_e_maximo_positivo():
    with pytest.raises(ValueError, match="fuso"):
        _em(E.FALHOU).reagendar(MAXIMO, datetime(2026, 12, 2, 12, 0))
    with pytest.raises(ValueError, match="fuso"):
        _em(E.ENFILEIRADA).despachar(datetime(2026, 12, 2, 12, 0))
    with pytest.raises(ValueError, match="maior que zero"):
        _em(E.FALHOU).reagendar(0, DEPOIS)


def test_uc01_entrega_e_imutavel_e_erro_e_de_dominio():
    with pytest.raises(dataclasses.FrozenInstanceError):
        _nova().estado = E.ENTREGUE
    assert issubclass(TransicaoInvalidaErro, HubNotificacoesErro)
