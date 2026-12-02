"""Casos de uso das API Keys: gerar, listar e revogar (UC03, RF11, #72).

A chave em claro só existe no retorno de `gerar` e é mostrada uma única
vez (RN06); depois disso o Hub conhece apenas o prefixo e o hash. Só se
gera chave para aplicação existente e ativa. Revogar é definitivo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, FrozenSet, Optional, Tuple

from src.application.gestao_aplicacoes import AplicacaoNaoEncontradaErro
from src.domain.api_key import ApiKey, ChaveGerada, PoliticaDaChave
from src.domain.excecoes import HubNotificacoesErro
from src.infrastructure.repositorio_api_keys import RepositorioApiKeys
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoes


class ApiKeyNaoEncontradaErro(HubNotificacoesErro):
    """Não existe chave com o id informado (404)."""


class AplicacaoInativaErro(HubNotificacoesErro):
    """Não se gera chave para aplicação desativada (409)."""


@dataclass(frozen=True)
class PedidoDeChave:
    """Campos do formulário E05."""

    aplicacao_id: str
    canais: FrozenSet[str]
    limite_por_minuto: int
    expira_em: Optional[datetime] = None


@dataclass(frozen=True)
class ChaveListada:
    """Linha da lista (E04): a chave, o nome da aplicação e o status de agora."""

    api_key: ApiKey
    aplicacao_nome: str
    status: str


def _agora() -> datetime:
    return datetime.now(timezone.utc)


class GestaoApiKeys:
    """Geração, consulta e revogação de chaves sobre os repositórios compartilhados."""

    def __init__(
        self, chaves: RepositorioApiKeys, aplicacoes: RepositorioAplicacoes,
        relogio: Callable[[], datetime] = _agora,
    ) -> None:
        self._chaves = chaves
        self._aplicacoes = aplicacoes
        self._relogio = relogio

    def gerar(self, pedido: PedidoDeChave) -> Tuple[ChaveGerada, str]:
        """Gera e grava a chave; devolve o resultado (com a chave em claro) e o nome da aplicação."""
        aplicacao = self._aplicacoes.buscar_por_id(pedido.aplicacao_id)
        if aplicacao is None:
            raise AplicacaoNaoEncontradaErro(f"Aplicação não encontrada: {pedido.aplicacao_id!r}")
        if not aplicacao.ativa:
            raise AplicacaoInativaErro("Ative a aplicação antes de gerar uma chave para ela")
        agora = self._relogio()
        if pedido.expira_em is not None and pedido.expira_em <= agora:
            raise ValueError("A data de expiração precisa estar no futuro")
        politica = PoliticaDaChave.criar(pedido.canais, pedido.limite_por_minuto, pedido.expira_em)
        gerada = ApiKey.gerar(aplicacao.id, politica, agora)
        self._chaves.salvar(gerada.api_key)
        return gerada, aplicacao.nome

    def listar(self, aplicacao_id: Optional[str] = None, status: Optional[str] = None) -> Tuple[ChaveListada, ...]:
        """Chaves da mais nova para a mais antiga, por aplicação e por status (ativa, expirada, revogada)."""
        agora = self._relogio()
        linhas = (self._listada(chave, agora) for chave in self._chaves.listar(aplicacao_id=aplicacao_id))
        return tuple(linha for linha in linhas if status in (None, linha.status))

    def revogar(self, id_chave: str) -> ChaveListada:
        chave = self._chaves.buscar_por_id(id_chave)
        if chave is None:
            raise ApiKeyNaoEncontradaErro(f"API Key não encontrada: {id_chave!r}")
        agora = self._relogio()
        revogada = chave.revogar(agora)
        self._chaves.salvar(revogada)
        return self._listada(revogada, agora)

    def _listada(self, chave: ApiKey, agora: datetime) -> ChaveListada:
        aplicacao = self._aplicacoes.buscar_por_id(chave.aplicacao_id)
        nome = aplicacao.nome if aplicacao is not None else "(aplicação removida)"
        return ChaveListada(chave, nome, chave.status(agora))
