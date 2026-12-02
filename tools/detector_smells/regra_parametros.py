"""Métodos com Muitos Parâmetros: mais de N parâmetros (sem contar self/cls)."""

from __future__ import annotations

from typing import List

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia, funcoes

SUGESTAO = "Introduce Parameter Object: agrupar os parâmetros relacionados em um objeto (DTO ou Value Object)."


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    achados = []
    for modulo in modulos:
        for nome, funcao in funcoes(modulo):
            args = funcao.args
            parametros = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs if a.arg not in ("self", "cls")]
            if len(parametros) > lim.parametros_max:
                achados.append(Ocorrencia(
                    "muitos_parametros", "Muitos Parâmetros", modulo.caminho, funcao.lineno, nome,
                    (f"{len(parametros)} parâmetros (limite {lim.parametros_max})",), SUGESTAO,
                    {"parametros": len(parametros)},
                ))
    return achados
