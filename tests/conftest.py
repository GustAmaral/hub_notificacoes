"""Fixtures compartilhadas para a suíte de testes unitários."""

from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest

from src.domain.value_objects import Email, Canal, APIKey, Conteudo
from src.domain.entidades import Notificacao, Tentativa, StatusTentativa
from src.domain.excecoes import (
    ChaveInvalidaErro,
    CanalNaoPermitidoErro,
    CanalNaoSuportadoErro,
    PayloadIncompletoErro,
)
from src.application.caso_uso import EnviarNotificacao
from src.adapters.base import CanalAdapter
from src.adapters.discord_adapter import DiscordAdapter
from src.adapters.email_adapter import EmailAdapter
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria


@pytest.fixture(autouse=True)
def _sem_rede(monkeypatch):
    """Impede que qualquer teste chame a rede de verdade.

    O transporte HTTP real do httpx passa a falhar como erro de conexão;
    httpx.MockTransport e o ASGITransport dos testes da API não são afetados.
    """

    def bloquear(_transporte, request):
        raise httpx.ConnectError("rede bloqueada nos testes", request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", bloquear)


@pytest.fixture
def api_key_valida():
    """API Key válida para uso nos testes."""
    return APIKey("chave-valida-exemplo")


@pytest.fixture
def email_valido():
    """E-mail válido para uso nos testes."""
    Email("usuario@exemplo.com")


@pytest.fixture
def canal_discord():
    """Canal Discord."""
    return Canal("discord")


@pytest.fixture
def canal_email():
    """Canal E-mail."""
    return Canal("email")


@pytest.fixture
def conteudo():
    """Conteúdo da notificação."""
    return Conteudo("Olá, esta é uma notificação de teste!")


@pytest.fixture
def repositorio():
    """Repositório de tentativas em memória."""
    return RepositorioTentativasEmMemoria()


@pytest.fixture
def adaptador_discord():
    """Adaptador Discord."""
    return DiscordAdapter()


@pytest.fixture
def adaptador_email():
    """Adaptador E-mail."""
    return EmailAdapter()


@pytest.fixture
def caso_uso(repositorio, adaptador_discord, adaptador_email):
    """Caso de uso EnviarNotificacao com dependências injetadas."""
    return EnviarNotificacao(
        repositorio=repositorio,
        adaptadores={
            "discord": adaptador_discord,
            "email": adaptador_email,
        },
    )


class AdapterFalso(CanalAdapter):
    """Adaptador falso para testes de roteamento e falha."""

    def __init__(self, canal: str, falhar: bool = False):
        self.canal = canal
        self.falhar = falhar
        self.formatou = False
        self.enviou = False

    def formatar(self, conteudo: str, destino: str) -> str:
        self.formatou = True
        return f"[{self.canal}] {conteudo}"

    def enviar(self, mensagem_formatada: str, destino: str) -> bool:
        self.enviou = True
        return not self.falhar

    def supports(self, canal: str) -> bool:
        return self.canal == canal


@pytest.fixture
def adapter_falso_sucesso():
    """Adaptador falso que sempre tem sucesso (suporta canal 'discord')."""
    return AdapterFalso(canal="discord", falhar=False)


@pytest.fixture
def adapter_falso_falha():
    """Adaptador falso que sempre falha (suporta canal 'discord')."""
    return AdapterFalso(canal="discord", falhar=True)


def autenticador_com_chaves(*chaves, canais=("discord", "email"), limite=1000):
    """AutenticadorDeChaves com uma aplicação ativa e as chaves em claro informadas.

    Substitui o antigo HUB_API_KEYS nos testes: as chaves entram no repositório
    só como hash, como as geradas pelo painel (#72).
    """
    from src.application.autenticador import AutenticadorDeChaves
    from src.application.limitador import LimitadorDeRequisicoes
    from src.domain.api_key import ApiKey, PoliticaDaChave, hash_da_chave
    from src.domain.aplicacao import Aplicacao
    from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria
    from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria

    aplicacoes, repositorio = RepositorioAplicacoesEmMemoria(), RepositorioApiKeysEmMemoria()
    aplicacao = Aplicacao.nova("Aplicação de teste")
    aplicacoes.salvar(aplicacao)
    politica = PoliticaDaChave.criar(canais, limite)
    for chave in chaves:
        repositorio.salvar(ApiKey(
            id=str(uuid4()), aplicacao_id=aplicacao.id, prefixo=chave[:17], hash=hash_da_chave(chave),
            politica=politica, criada_em=datetime.now(timezone.utc),
        ))
    return AutenticadorDeChaves(chaves=repositorio, aplicacoes=aplicacoes, limitador=LimitadorDeRequisicoes())
