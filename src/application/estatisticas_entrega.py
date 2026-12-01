"""Estatísticas de entrega calculadas sobre um conjunto de tentativas (RF14)."""

from __future__ import annotations

from typing import Dict, List

from src.domain.entidades import StatusTentativa, Tentativa


class EstatisticasEntrega:
    """Calcula totais, taxa de sucesso e latências de uma lista de tentativas."""

    def __init__(self, tentativas: List[Tentativa]) -> None:
        self._tentativas = list(tentativas)

    def total(self) -> int:
        return len(self._tentativas)

    def total_por_canal(self) -> Dict[str, int]:
        contagem: Dict[str, int] = {}
        for t in self._tentativas:
            contagem[t.canal] = contagem.get(t.canal, 0) + 1
        return contagem

    def taxa_sucesso(self) -> float:
        if not self._tentativas:
            return 0.0
        entregues = sum(t.status == StatusTentativa.ENTREGUE for t in self._tentativas)
        return entregues / self.total()

    def latencia_media(self) -> float:
        if not self._tentativas:
            return 0.0
        return sum(t.latencia_ms for t in self._tentativas) / self.total()

    def latencia_maxima(self) -> float:
        return max((t.latencia_ms for t in self._tentativas), default=0.0)

    def canal_mais_usado(self) -> str | None:
        contagem = self.total_por_canal()
        if not contagem:
            return None
        return max(contagem, key=contagem.get)
