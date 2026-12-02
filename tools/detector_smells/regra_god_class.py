"""God Class (slide 152): LOC alto AND HS-LCOM alto AND FAN-IN alto."""

from __future__ import annotations

import ast
from typing import Dict, List, Set

from tools.detector_smells.limiares import Limiares
from tools.detector_smells.modelo import Modulo, Ocorrencia, classes, linhas_codigo

SUGESTAO = "Extract Class: separar as responsabilidades em classes menores (SRP)."


def _atributos_por_metodo(classe: ast.ClassDef) -> Dict[str, Set[str]]:
    """Atributos de instância usados por cada método (o construtor fica de fora)."""
    metodos = [n for n in classe.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    nomes_metodos = {m.name for m in metodos}
    usados: Dict[str, Set[str]] = {}
    for metodo in metodos:
        if metodo.name == "__init__":
            continue
        usados[metodo.name] = {
            n.attr
            for n in ast.walk(metodo)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"
            and n.attr not in nomes_metodos
        }
    return usados


def lcom_hs(classe: ast.ClassDef) -> float:
    """LCOM de Henderson-Sellers: 0 = coesão total; 1 = nenhum atributo compartilhado."""
    usados = _atributos_por_metodo(classe)
    m = len(usados)
    atributos = set().union(*usados.values()) if usados else set()
    if m <= 1 or not atributos:
        return 0.0
    media = sum(sum(a in s for s in usados.values()) for a in atributos) / len(atributos)
    return (media - m) / (1 - m)


def _nomes_usados(modulo: Modulo) -> Set[str]:
    nomes: Set[str] = set()
    for no in ast.walk(modulo.arvore):
        if isinstance(no, ast.Name):
            nomes.add(no.id)
        elif isinstance(no, ast.Attribute):
            nomes.add(no.attr)
        elif isinstance(no, ast.alias):
            nomes.add(no.name.split(".")[-1])
    return nomes


def fan_in(nome: str, proprio: Modulo, uso_por_modulo: Dict[str, Set[str]]) -> int:
    """Quantos outros módulos referenciam a classe."""
    return sum(1 for caminho, nomes in uso_por_modulo.items() if caminho != proprio.caminho and nome in nomes)


def detectar(modulos: List[Modulo], lim: Limiares) -> List[Ocorrencia]:
    uso = {m.caminho: _nomes_usados(m) for m in modulos}
    achados = []
    for modulo in modulos:
        for classe in classes(modulo):
            loc = linhas_codigo(modulo, classe)
            lcom = lcom_hs(classe)
            entrada = fan_in(classe.name, modulo, uso)
            if loc >= lim.god_class_loc and lcom >= lim.god_class_lcom and entrada >= lim.god_class_fan_in:
                achados.append(Ocorrencia(
                    "god_class", "God Class", modulo.caminho, classe.lineno, classe.name,
                    (f"LOC {loc} (limite {lim.god_class_loc})", f"HS-LCOM {lcom:.2f} (limite {lim.god_class_lcom})",
                     f"FAN-IN {entrada} (limite {lim.god_class_fan_in})"),
                    SUGESTAO, {"loc": loc, "hs_lcom": round(lcom, 2), "fan_in": entrada},
                ))
    return achados
