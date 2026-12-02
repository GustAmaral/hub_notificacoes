"""Métodos Longos: mais de N linhas de código (referência do material: 20)."""

from __future__ import annotations

from typing import List

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia, funcoes, linhas_codigo

SUGESTAO = "Extract Method: dividir em funções curtas e coesas, cada uma com uma única tarefa."


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    achados = []
    for modulo in modulos:
        for nome, funcao in funcoes(modulo):
            loc = linhas_codigo(modulo, funcao)
            if loc > lim.metodo_longo_max_linhas:
                achados.append(Ocorrencia(
                    "metodo_longo", "Método Longo", modulo.caminho, funcao.lineno, nome,
                    (f"{loc} linhas de código (limite {lim.metodo_longo_max_linhas})",), SUGESTAO, {"loc": loc},
                ))
    return achados
