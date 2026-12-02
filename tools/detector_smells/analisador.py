"""Orquestra as regras sobre um diretório ou sobre fontes em memória."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Callable, Dict, List

from tools.detector_smells import (
    regra_duplicado,
    regra_globais,
    regra_god_class,
    regra_metodo_longo,
    regra_mutaveis,
    regra_parametros,
)
from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia

Regra = Callable[[List[Modulo], Limiares], List[Ocorrencia]]

REGRAS: Dict[str, Regra] = {
    "god_class": regra_god_class.detectar,
    "codigo_duplicado": regra_duplicado.detectar,
    "variavel_global": regra_globais.detectar,
    "objeto_mutavel": regra_mutaveis.detectar,
    "metodo_longo": regra_metodo_longo.detectar,
    "muitos_parametros": regra_parametros.detectar,
}


def _modulo(caminho: str, fonte: str) -> Modulo:
    return Modulo(caminho, ast.parse(fonte), tuple(fonte.splitlines()))


def analisar_fontes(fontes: Dict[str, str], lim: Limiares) -> List[Ocorrencia]:
    modulos = [_modulo(c, f) for c, f in sorted(fontes.items())]
    achados: List[Ocorrencia] = []
    for nome in lim.regras_ativas:
        achados.extend(REGRAS[nome](modulos, lim))
    return sorted(achados, key=lambda o: (o.arquivo, o.linha, o.smell))


def analisar_diretorio(raiz: Path, lim: Limiares) -> List[Ocorrencia]:
    fontes = {
        p.as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(Path(raiz).rglob("*.py"))
        if ".venv" not in p.parts and "__pycache__" not in p.parts
    }
    return analisar_fontes(fontes, lim)
