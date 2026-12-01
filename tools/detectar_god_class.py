"""Detector de God Class por análise estática (módulo ast).

Uma classe é reportada quando ultrapassa QUALQUER limite configurado:
  - número de métodos (aproximação de WMC com peso 1 por método)
  - número de linhas da classe
  - número de atributos de instância distintos (self.x = ...)

Uso:
    python tools/detectar_god_class.py [diretório] [--max-metodos N]
        [--max-linhas N] [--max-atributos N] [--saida arquivo.json]

Saída: lista JSON de ocorrências em stdout (ou arquivo). Código de saída 0
sempre que a análise roda; quem consome o JSON decide o que fazer.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

LIMITE_METODOS = 15
LIMITE_LINHAS = 200
LIMITE_ATRIBUTOS = 10


@dataclass(frozen=True)
class Limites:
    max_metodos: int = LIMITE_METODOS
    max_linhas: int = LIMITE_LINHAS
    max_atributos: int = LIMITE_ATRIBUTOS


@dataclass(frozen=True)
class Ocorrencia:
    arquivo: str
    classe: str
    linha: int
    metodos: int
    linhas: int
    atributos: int
    motivos: tuple[str, ...]

    @property
    def titulo(self) -> str:
        """Título estável: permite não duplicar issues já abertas."""
        return f"God Class: {self.classe} ({self.arquivo})"


def _contar_metodos(classe: ast.ClassDef) -> int:
    tipos = (ast.FunctionDef, ast.AsyncFunctionDef)
    return sum(isinstance(no, tipos) for no in classe.body)


def _contar_atributos(classe: ast.ClassDef) -> int:
    nomes = set()
    for no in ast.walk(classe):
        if isinstance(no, ast.Attribute) and isinstance(no.ctx, ast.Store):
            if isinstance(no.value, ast.Name) and no.value.id == "self":
                nomes.add(no.attr)
    return len(nomes)


def _motivos(metodos: int, linhas: int, atributos: int, limites: Limites) -> tuple[str, ...]:
    motivos = []
    if metodos > limites.max_metodos:
        motivos.append(f"{metodos} métodos (limite {limites.max_metodos})")
    if linhas > limites.max_linhas:
        motivos.append(f"{linhas} linhas (limite {limites.max_linhas})")
    if atributos > limites.max_atributos:
        motivos.append(f"{atributos} atributos (limite {limites.max_atributos})")
    return tuple(motivos)


def analisar_fonte(fonte: str, arquivo: str, limites: Limites) -> list[Ocorrencia]:
    """Analisa o código-fonte de um módulo e devolve as God Classes."""
    ocorrencias = []
    for no in ast.walk(ast.parse(fonte)):
        if not isinstance(no, ast.ClassDef):
            continue
        metodos = _contar_metodos(no)
        linhas = (no.end_lineno or no.lineno) - no.lineno + 1
        atributos = _contar_atributos(no)
        motivos = _motivos(metodos, linhas, atributos, limites)
        if motivos:
            ocorrencias.append(
                Ocorrencia(arquivo, no.name, no.lineno, metodos, linhas, atributos, motivos)
            )
    return ocorrencias


def analisar_diretorio(raiz: Path, limites: Limites) -> list[Ocorrencia]:
    ocorrencias = []
    for caminho in sorted(raiz.rglob("*.py")):
        if ".venv" in caminho.parts or "__pycache__" in caminho.parts:
            continue
        fonte = caminho.read_text(encoding="utf-8")
        ocorrencias.extend(analisar_fonte(fonte, caminho.as_posix(), limites))
    return ocorrencias


def _ler_argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("diretorio", nargs="?", default="src")
    parser.add_argument("--max-metodos", type=int, default=LIMITE_METODOS)
    parser.add_argument("--max-linhas", type=int, default=LIMITE_LINHAS)
    parser.add_argument("--max-atributos", type=int, default=LIMITE_ATRIBUTOS)
    parser.add_argument("--saida", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _ler_argumentos(argv)
    limites = Limites(args.max_metodos, args.max_linhas, args.max_atributos)
    ocorrencias = analisar_diretorio(Path(args.diretorio), limites)
    dados = [{**asdict(o), "titulo": o.titulo} for o in ocorrencias]
    texto = json.dumps(dados, ensure_ascii=False, indent=2)
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
    else:
        print(texto)
    print(f"{len(ocorrencias)} God Class(es) encontrada(s).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
