"""Testes da montagem da API depois de extrair a rota de envio (#33, #34).

Rastreabilidade: RF01 (rota de envio registrada) e RF02 (erros de domínio
viram 401/422/400).
"""

import pytest

from src.api.main import criar_app
from src.api.rotas_notificacoes import status_do_erro
from src.application.caso_uso import EnviarNotificacao
from src.domain.excecoes import (
    CanalNaoSuportadoErro,
    ChaveInvalidaErro,
    DestinoInvalidoErro,
    EntregaFalhouErro,
    PayloadIncompletoErro,
)
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria
from tests.conftest import AdapterFalso


def _caso_uso():
    return EnviarNotificacao(
        repositorio=RepositorioTentativasEmMemoria(),
        adaptadores={"discord": AdapterFalso(canal="discord")},
        chaves_validas={"k"},
    )


@pytest.mark.parametrize(
    ("erro", "esperado"),
    [
        (ChaveInvalidaErro("x"), 401),
        (PayloadIncompletoErro("x"), 422),
        (DestinoInvalidoErro("x"), 422),  # subclasse herda o status da base
        (CanalNaoSuportadoErro("x"), 400),
        (EntregaFalhouErro("x"), None),  # não acontece no aceite; viraria 500
        (RuntimeError("x"), None),
    ],
)
def test_status_do_erro(erro, esperado):
    assert status_do_erro(erro) == esperado


def test_rota_de_envio_aparece_no_openapi():
    caminhos = criar_app(caso_uso=_caso_uso()).openapi()["paths"]
    assert "post" in caminhos["/notificacoes"]


def test_cada_app_usa_o_proprio_caso_de_uso():
    caso_uso = _caso_uso()
    assert criar_app(caso_uso=caso_uso).state.caso_uso is caso_uso
    assert criar_app().state.caso_uso is not caso_uso


def test_main_reexporta_os_modelos_da_rota():
    from src.api import main, rotas_notificacoes

    assert main.NotificacaoRequest is rotas_notificacoes.NotificacaoRequest
    assert main.NotificacaoResponse is rotas_notificacoes.NotificacaoResponse
