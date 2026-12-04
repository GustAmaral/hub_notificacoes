"""Consultas de notificações para o painel: lista (Q01, #80) e detalhe (Q02, #81).

A lista filtra por aplicação, canal, estado e período, do mais novo para o
mais antigo, com paginação. O estado de uma notificação resume os das suas
entregas (uma por canal): pendente de reenvio pesa mais que em andamento,
que pesa mais que entregue, que pesa mais que cancelada ou rejeitada.
O destino nunca sai daqui completo: só mascarado (RNF03).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from src.domain.entidades import Notificacao, Tentativa
from src.domain.entrega import Entrega, EstadoEntrega
from src.domain.excecoes import HubNotificacoesErro
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoes
from src.infrastructure.repositorio_notificacoes import FiltroNotificacoes, RepositorioNotificacoes
from src.infrastructure.repositorio_tentativas import RepositorioTentativas

# Menor número = pesa mais no resumo da notificação.
PESO_DO_ESTADO: Dict[EstadoEntrega, int] = {
    EstadoEntrega.FALHA_DEFINITIVA: 0, EstadoEntrega.FALHOU: 1, EstadoEntrega.REAGENDADA: 2,
    EstadoEntrega.RECEBIDA: 3, EstadoEntrega.ENFILEIRADA: 4, EstadoEntrega.EM_ENVIO: 5,
    EstadoEntrega.ENTREGUE: 6, EstadoEntrega.CANCELADA: 7, EstadoEntrega.REJEITADA: 8,
}
SEM_APLICACAO = "(sem aplicação)"


class NotificacaoNaoEncontradaErro(HubNotificacoesErro):
    """Não existe notificação com o id informado (404)."""


def estado_da_notificacao(entregas: List[Entrega]) -> Optional[EstadoEntrega]:
    """Resumo dos estados das entregas; None se a notificação não tem entrega."""
    return min((e.estado for e in entregas), key=PESO_DO_ESTADO.__getitem__, default=None)


@dataclass(frozen=True)
class NotificacaoResumo:
    """Linha da lista (E07)."""

    notificacao: Notificacao
    aplicacao_nome: str
    entregas: Tuple[Entrega, ...]

    @property
    def estado(self) -> Optional[EstadoEntrega]:
        return estado_da_notificacao(list(self.entregas))

    @property
    def tentativas(self) -> int:
        return sum(e.tentativas for e in self.entregas)


@dataclass(frozen=True)
class PaginaNotificacoes:
    itens: Tuple[NotificacaoResumo, ...]
    total: int
    pagina: int
    por_pagina: int


@dataclass(frozen=True)
class EntregaDetalhada:
    """Uma entrega do detalhe (E09) e as suas tentativas, da primeira para a última."""

    entrega: Entrega
    tentativas: Tuple[Tentativa, ...]


@dataclass(frozen=True)
class NotificacaoDetalhada:
    resumo: NotificacaoResumo
    entregas: Tuple[EntregaDetalhada, ...]


class ConsultaNotificacoes:
    """Lê notificações, entregas e tentativas e junta o nome da aplicação."""

    def __init__(self, notificacoes: RepositorioNotificacoes, tentativas: RepositorioTentativas,
                 aplicacoes: RepositorioAplicacoes) -> None:
        self._notificacoes = notificacoes
        self._tentativas = tentativas
        self._aplicacoes = aplicacoes

    def listar(self, filtro: FiltroNotificacoes) -> PaginaNotificacoes:
        if filtro.de and filtro.ate and filtro.de > filtro.ate:
            raise ValueError("A data inicial não pode ser depois da final")
        encontradas, total = self._notificacoes.listar(filtro)
        itens = tuple(self._resumo(n, entregas) for n, entregas in encontradas)
        return PaginaNotificacoes(itens, total, filtro.pagina, filtro.por_pagina)

    def detalhar(self, id_notificacao: str) -> NotificacaoDetalhada:
        notificacao = self._notificacoes.buscar_notificacao(id_notificacao)
        if notificacao is None:
            raise NotificacaoNaoEncontradaErro(f"Notificação não encontrada: {id_notificacao!r}")
        entregas = self._notificacoes.entregas_da_notificacao(id_notificacao)
        detalhadas = tuple(EntregaDetalhada(e, tuple(self._tentativas.da_entrega(e.id))) for e in entregas)
        return NotificacaoDetalhada(self._resumo(notificacao, entregas), detalhadas)

    def _resumo(self, notificacao: Notificacao, entregas: List[Entrega]) -> NotificacaoResumo:
        aplicacao = self._aplicacoes.buscar_por_id(notificacao.aplicacao_id) if notificacao.aplicacao_id else None
        nome = aplicacao.nome if aplicacao is not None else SEM_APLICACAO
        return NotificacaoResumo(notificacao, nome, tuple(entregas))

