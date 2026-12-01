"""Consulta de histórico e estatísticas de entrega (RF13, RF14).

Versão inicial reunindo filtros, estatísticas e exportação numa só classe.
"""

from __future__ import annotations

import csv
import io
from typing import Dict, List

from src.domain.entidades import StatusTentativa, Tentativa
from src.infrastructure.repositorio_tentativas import RepositorioTentativas


class GerenciadorHistorico:
    """Concentra filtros, estatísticas, exportação e relatório de entregas."""

    def __init__(self, repositorio: RepositorioTentativas) -> None:
        self._repositorio = repositorio
        self._ultimo_filtro_canal: str | None = None
        self._ultimo_filtro_status: StatusTentativa | None = None

    # --- histórico ---
    def todas(self) -> List[Tentativa]:
        return self._repositorio.listar()

    def por_canal(self, canal: str) -> List[Tentativa]:
        self._ultimo_filtro_canal = canal
        return [t for t in self.todas() if t.canal == canal]

    def por_status(self, status: StatusTentativa) -> List[Tentativa]:
        self._ultimo_filtro_status = status
        return [t for t in self.todas() if t.status == status]

    def falhas(self) -> List[Tentativa]:
        return self.por_status(StatusTentativa.FALHOU)

    def entregues(self) -> List[Tentativa]:
        return self.por_status(StatusTentativa.ENTREGUE)

    # --- estatísticas ---
    def total(self) -> int:
        return len(self.todas())

    def total_por_canal(self) -> Dict[str, int]:
        contagem: Dict[str, int] = {}
        for t in self.todas():
            contagem[t.canal] = contagem.get(t.canal, 0) + 1
        return contagem

    def taxa_sucesso(self) -> float:
        if not self.todas():
            return 0.0
        return len(self.entregues()) / self.total()

    def latencia_media(self) -> float:
        tentativas = self.todas()
        if not tentativas:
            return 0.0
        return sum(t.latencia_ms for t in tentativas) / len(tentativas)

    def latencia_maxima(self) -> float:
        return max((t.latencia_ms for t in self.todas()), default=0.0)

    def canal_mais_usado(self) -> str | None:
        contagem = self.total_por_canal()
        if not contagem:
            return None
        return max(contagem, key=contagem.get)

    # --- exportação ---
    def exportar_csv(self) -> str:
        saida = io.StringIO()
        escritor = csv.writer(saida)
        escritor.writerow(["id", "canal", "destino", "status", "latencia_ms", "erro"])
        for t in self.todas():
            escritor.writerow([t.id, t.canal, t.destino, t.status.value, t.latencia_ms, t.erro or ""])
        return saida.getvalue()

    def exportar_linhas(self) -> List[str]:
        return [self._formatar_linha(t) for t in self.todas()]

    def _formatar_linha(self, t: Tentativa) -> str:
        return f"{t.timestamp} [{t.canal}] {t.status.value} {t.latencia_ms:.1f}ms"

    # --- relatório ---
    def relatorio_resumido(self) -> str:
        return (
            f"Total: {self.total()} | Sucesso: {self.taxa_sucesso():.0%} | "
            f"Latência média: {self.latencia_media():.1f}ms | "
            f"Canal mais usado: {self.canal_mais_usado()}"
        )
