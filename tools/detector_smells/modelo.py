"""Tipos e utilitários compartilhados pelas regras de detecção."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Tuple


@dataclass(frozen=True)
class Modulo:
    """Arquivo-fonte já analisado."""

    caminho: str
    arvore: ast.Module
    linhas: Tuple[str, ...]


@dataclass(frozen=True)
class Ocorrencia:
    """Uma instância de smell encontrada."""

    smell: str
    nome: str
    arquivo: str
    linha: int
    simbolo: str
    motivos: Tuple[str, ...]
    sugestao: str
    metricas: Dict[str, float] = field(default_factory=dict)

    @property
    def titulo(self) -> str:
        """Título estável: permite não duplicar issues já abertas."""
        return f"{self.nome}: {self.simbolo} ({self.arquivo})"


def docstring_intervalo(no: ast.AST) -> Optional[Tuple[int, int]]:
    corpo = getattr(no, "body", [])
    if corpo and isinstance(corpo[0], ast.Expr):
        valor = getattr(corpo[0], "value", None)
        if isinstance(valor, ast.Constant) and isinstance(valor.value, str):
            return corpo[0].lineno, corpo[0].end_lineno or corpo[0].lineno
    return None


def linhas_codigo(modulo: Modulo, no: ast.AST) -> int:
    """LOC: linhas não vazias, sem comentários puros e sem docstring."""
    inicio, fim = no.lineno, no.end_lineno or no.lineno
    doc = docstring_intervalo(no)
    total = 0
    for numero in range(inicio, fim + 1):
        if doc and doc[0] <= numero <= doc[1]:
            continue
        texto = modulo.linhas[numero - 1].strip()
        if texto and not texto.startswith("#"):
            total += 1
    return total


def funcoes(modulo: Modulo) -> Iterator[Tuple[str, ast.AST]]:
    """Percorre funções e métodos (inclusive aninhados) com o nome qualificado."""

    def visitar(no: ast.AST, prefixo: str) -> Iterator[Tuple[str, ast.AST]]:
        for filho in ast.iter_child_nodes(no):
            if isinstance(filho, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nome = f"{prefixo}{filho.name}"
                yield nome, filho
                yield from visitar(filho, f"{nome}.")
            elif isinstance(filho, ast.ClassDef):
                yield from visitar(filho, f"{prefixo}{filho.name}.")
            else:
                yield from visitar(filho, prefixo)

    return visitar(modulo.arvore, "")


def classes(modulo: Modulo) -> List[ast.ClassDef]:
    return [n for n in ast.walk(modulo.arvore) if isinstance(n, ast.ClassDef)]
