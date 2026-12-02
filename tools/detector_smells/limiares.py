"""Limiares de cada regra, ajustáveis por arquivo JSON (tools/smells_limiares.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Dict, Optional


@dataclass(frozen=True)
class Limiares:
    god_class_loc: int = 80
    god_class_lcom: float = 0.8
    god_class_fan_in: int = 3
    duplicado_min_comandos: int = 5
    metodo_longo_max_linhas: int = 20
    parametros_max: int = 4
    regras_ativas: tuple = field(
        default=("god_class", "codigo_duplicado", "variavel_global", "objeto_mutavel", "metodo_longo", "muitos_parametros")
    )


def carregar_limiares(caminho: Optional[Path] = None) -> Limiares:
    """Lê o JSON (se existir) sobrepondo os valores padrão; chaves desconhecidas são erro."""
    if caminho is None or not Path(caminho).exists():
        return Limiares()
    dados: Dict = json.loads(Path(caminho).read_text(encoding="utf-8"))
    validos = {f.name for f in fields(Limiares)}
    desconhecidas = set(dados) - validos
    if desconhecidas:
        raise ValueError(f"Chaves desconhecidas em {caminho}: {sorted(desconhecidas)}")
    if "regras_ativas" in dados:
        dados["regras_ativas"] = tuple(dados["regras_ativas"])
    return Limiares(**dados)
