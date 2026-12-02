"""Código Duplicado: clones tipo 2 (mesma estrutura, nomes e literais diferentes)."""

from __future__ import annotations

import ast
import copy
import hashlib
from collections import defaultdict
from typing import Dict, List, Tuple

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia, docstring_intervalo, funcoes

SUGESTAO = "Extract Method / Pull Up: reunir a lógica repetida em uma única função reutilizável."


class _Normalizador(ast.NodeTransformer):
    def visit_Name(self, no: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id="_", ctx=no.ctx), no)

    def visit_arg(self, no: ast.arg) -> ast.AST:
        no.arg, no.annotation = "_", None
        return no

    def visit_Constant(self, no: ast.Constant) -> ast.AST:
        return ast.copy_location(ast.Constant(value=0), no)

    def visit_Attribute(self, no: ast.Attribute) -> ast.AST:
        self.generic_visit(no)
        no.attr = "_"
        return no


def _corpo_sem_docstring(funcao: ast.AST) -> List[ast.stmt]:
    return funcao.body[1:] if docstring_intervalo(funcao) else list(funcao.body)


def _comandos(corpo: List[ast.stmt]) -> int:
    return sum(isinstance(n, ast.stmt) for c in corpo for n in ast.walk(c))


def _assinatura(corpo: List[ast.stmt]) -> str:
    normalizado = ast.Module(
        body=[ast.fix_missing_locations(_Normalizador().visit(copy.deepcopy(c))) for c in corpo], type_ignores=[]
    )
    return hashlib.sha1(ast.dump(normalizado).encode("utf-8")).hexdigest()


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    grupos: Dict[str, List[Tuple[str, str, int]]] = defaultdict(list)
    for modulo in modulos:
        for nome, funcao in funcoes(modulo):
            corpo = _corpo_sem_docstring(funcao)
            if _comandos(corpo) >= lim.duplicado_min_comandos:
                grupos[_assinatura(corpo)].append((nome, modulo.caminho, funcao.lineno))
    achados = []
    for membros in grupos.values():
        if len(membros) < 2:
            continue
        membros = sorted(membros)
        simbolo = " ~ ".join(n for n, _, _ in membros)
        arquivos = sorted({c for _, c, _ in membros})
        achados.append(Ocorrencia(
            "codigo_duplicado", "Código Duplicado", ", ".join(arquivos), membros[0][2], simbolo,
            (f"{len(membros)} funções com a mesma estrutura (mínimo de {lim.duplicado_min_comandos} comandos)",),
            SUGESTAO, {"ocorrencias": len(membros)},
        ))
    return achados
