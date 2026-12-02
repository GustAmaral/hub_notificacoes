"""Detecta code smells em um diretório e escreve as ocorrências em JSON.

Uso (a partir da raiz do repositório):
    python tools/detectar_smells.py [diretório] [--limiares arquivo.json] [--saida arquivo.json]

Regras: God Class, Código Duplicado, Variável Global, Objeto Mutável, Método Longo e
Muitos Parâmetros. Veja docs/SMELLS.md. Retorna 0 sempre que a análise roda; quem
consome o JSON decide o que fazer com as ocorrências.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from tools.detector_smells import analisar_diretorio, carregar_limiares  # noqa: E402

LIMIARES_PADRAO = Path(__file__).resolve().parent / "smells_limiares.json"


def _argumentos(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("diretorio", nargs="?", default="src")
    parser.add_argument("--limiares", type=Path, default=LIMIARES_PADRAO)
    parser.add_argument("--saida", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _argumentos(argv)
    ocorrencias = analisar_diretorio(Path(args.diretorio), carregar_limiares(args.limiares))
    dados = [{**asdict(o), "titulo": o.titulo} for o in ocorrencias]
    texto = json.dumps(dados, ensure_ascii=False, indent=2)
    if args.saida:
        args.saida.write_text(texto, encoding="utf-8")
    else:
        print(texto)
    por_tipo = {}
    for o in ocorrencias:
        por_tipo[o.nome] = por_tipo.get(o.nome, 0) + 1
    resumo = ", ".join(f"{n}: {q}" for n, q in sorted(por_tipo.items())) or "nenhum"
    print(f"{len(ocorrencias)} smell(s) encontrado(s) ({resumo}).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
