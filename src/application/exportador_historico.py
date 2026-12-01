"""Exportação do histórico de entregas em CSV e em linhas de texto (RF13)."""

from __future__ import annotations

import csv
import io
from typing import List

from src.domain.entidades import Tentativa


class ExportadorHistorico:
    """Converte tentativas de entrega em formatos de saída."""

    CABECALHO = ["id", "canal", "destino", "status", "latencia_ms", "erro"]

    def __init__(self, tentativas: List[Tentativa]) -> None:
        self._tentativas = list(tentativas)

    def csv(self) -> str:
        saida = io.StringIO()
        escritor = csv.writer(saida)
        escritor.writerow(self.CABECALHO)
        for t in self._tentativas:
            escritor.writerow(
                [t.id, t.canal, t.destino, t.status.value, t.latencia_ms, t.erro or ""]
            )
        return saida.getvalue()

    def linhas(self) -> List[str]:
        return [
            f"{t.timestamp} [{t.canal}] {t.status.value} {t.latencia_ms:.1f}ms"
            for t in self._tentativas
        ]
