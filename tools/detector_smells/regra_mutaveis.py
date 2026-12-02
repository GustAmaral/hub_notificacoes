"""Objetos Mutáveis: dataclasses que não são imutáveis (frozen=True)."""

from __future__ import annotations

import ast
from typing import List

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia, classes

SUGESTAO = "Declarar `@dataclass(frozen=True)` e criar novas instâncias em vez de alterar o estado."


def _eh_dataclass(decorador: ast.AST) -> bool:
    alvo = decorador.func if isinstance(decorador, ast.Call) else decorador
    return ast.unparse(alvo).split(".")[-1] == "dataclass"


def _congelada(decorador: ast.AST) -> bool:
    if not isinstance(decorador, ast.Call):
        return False
    return any(k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True for k in decorador.keywords)


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    achados = []
    for modulo in modulos:
        for classe in classes(modulo):
            decoradores = [d for d in classe.decorator_list if _eh_dataclass(d)]
            if decoradores and not any(_congelada(d) for d in decoradores):
                achados.append(Ocorrencia("objeto_mutavel", "Objeto Mutável", modulo.caminho, classe.lineno, classe.name,
                                          ("dataclass sem frozen=True",), SUGESTAO))
    return achados
