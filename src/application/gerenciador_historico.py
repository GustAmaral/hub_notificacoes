"""Consulta de histórico de entregas (RF13).

Filtra as tentativas registradas e delega estatísticas (RF14) e exportação
para classes especializadas.
"""

from __future__ import annotations

from typing import List, Optional

from src.application.estatisticas_entrega import EstatisticasEntrega
from src.application.exportador_historico import ExportadorHistorico
from src.domain.entidades import StatusTentativa, Tentativa
from src.infrastructure.repositorio_tentativas import RepositorioTentativas


class GerenciadorHistorico:
    """Ponto de entrada para consultar o histórico de tentativas."""

    def __init__(self, repositorio: RepositorioTentativas) -> None:
        self._repositorio = repositorio

    def todas(self) -> List[Tentativa]:
        return self._repositorio.listar()

    def por_canal(self, canal: str) -> List[Tentativa]:
        return [t for t in self.todas() if t.canal == canal]

    def por_status(self, status: StatusTentativa) -> List[Tentativa]:
        return [t for t in self.todas() if t.status == status]

    def consultar(
        self,
        canal: Optional[str] = None,
        status: Optional[StatusTentativa] = None,
        limite: Optional[int] = None,
    ) -> List[Tentativa]:
        """Tentativas mais recentes primeiro, com filtros opcionais (RF13)."""
        itens = [
            t for t in reversed(self.todas())
            if canal in (None, t.canal) and status in (None, t.status)
        ]
        return itens[:limite]

    def falhas(self) -> List[Tentativa]:
        return self.por_status(StatusTentativa.FALHOU)

    def entregues(self) -> List[Tentativa]:
        return self.por_status(StatusTentativa.ENTREGUE)

    def estatisticas(self) -> EstatisticasEntrega:
        return EstatisticasEntrega(self.todas())

    def exportador(self) -> ExportadorHistorico:
        return ExportadorHistorico(self.todas())

    def relatorio_resumido(self) -> str:
        est = self.estatisticas()
        return (
            f"Total: {est.total()} | Sucesso: {est.taxa_sucesso():.0%} | "
            f"Latência média: {est.latencia_media():.1f}ms | "
            f"Canal mais usado: {est.canal_mais_usado()}"
        )
