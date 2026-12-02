"""Variáveis Globais: instrução `global` ou estrutura mutável de módulo alterada por funções."""

from __future__ import annotations

import ast
from typing import Dict, List

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia

SUGESTAO = "Injetar a dependência (ou encapsular o estado em uma classe) em vez de usar estado de módulo."
METODOS_MUTADORES = {"append", "extend", "insert", "add", "update", "pop", "remove", "clear", "setdefault", "discard"}
FABRICAS_MUTAVEIS = {"list", "dict", "set", "defaultdict", "deque"}


def _mutavel(valor: ast.AST) -> bool:
    if isinstance(valor, (ast.List, ast.Dict, ast.Set)):
        return True
    return isinstance(valor, ast.Call) and getattr(valor.func, "id", None) in FABRICAS_MUTAVEIS


def _globais_mutaveis(modulo: Modulo) -> Dict[str, int]:
    achados: Dict[str, int] = {}
    for no in modulo.arvore.body:
        if isinstance(no, ast.Assign) and _mutavel(no.value):
            for alvo in no.targets:
                if isinstance(alvo, ast.Name) and not alvo.id.startswith("__"):
                    achados[alvo.id] = no.lineno
    return achados


def _alterada_em_funcao(modulo: Modulo, nome: str) -> bool:
    for funcao in (n for n in ast.walk(modulo.arvore) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
        for no in ast.walk(funcao):
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute):
                if isinstance(no.func.value, ast.Name) and no.func.value.id == nome and no.func.attr in METODOS_MUTADORES:
                    return True
            if isinstance(no, (ast.Assign, ast.AugAssign, ast.Delete)):
                alvos = no.targets if not isinstance(no, ast.AugAssign) else [no.target]
                if any(isinstance(a, ast.Subscript) and isinstance(a.value, ast.Name) and a.value.id == nome for a in alvos):
                    return True
    return False


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    achados = []
    for modulo in modulos:
        for no in ast.walk(modulo.arvore):
            if isinstance(no, ast.Global):
                for nome in no.names:
                    achados.append(Ocorrencia("variavel_global", "Variável Global", modulo.caminho, no.lineno, nome,
                                              ("instrução `global` altera estado de módulo",), SUGESTAO))
        for nome, linha in _globais_mutaveis(modulo).items():
            if _alterada_em_funcao(modulo, nome):
                achados.append(Ocorrencia("variavel_global", "Variável Global", modulo.caminho, linha, nome,
                                          ("estrutura mutável de módulo alterada dentro de funções",), SUGESTAO))
    return achados
