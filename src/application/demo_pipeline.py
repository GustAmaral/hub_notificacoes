"""Código da demonstração ao vivo do pipeline (seminário INF323).

Não faz parte do produto: sai com `bash tools/demo_pipeline.sh limpar` depois da apresentação.
"""

from dataclasses import dataclass

ROTULOS = {"Entregue": "entregue", "Falhou": "falhou", "Reagendada": "reagendada"}

def rotulo_do_status(status: str) -> str:
    """Texto curto mostrado no painel para um status de entrega."""
    return ROTULOS.get(status, "desconhecido")

@dataclass(frozen=True)
class Aviso:
    """Dados de um aviso agrupados num objeto (Introduce Parameter Object)."""

    titulo: str
    corpo: str
    canal: str
    destino: str
    prioridade: str = "normal"


def montar_aviso(aviso: Aviso) -> str:
    """Monta o texto de um aviso para um canal."""
    marca = "[!] " if aviso.prioridade == "alta" else ""
    return f"{marca}{aviso.titulo}: {aviso.corpo} ({aviso.canal} -> {aviso.destino})"

def _canais(entregas):
    """Canais distintos das entregas, em ordem alfabética."""
    return sorted({canal for canal, _ in entregas})


def resumo_do_dia(entregas):
    """Resumo em texto das entregas do dia (lista de pares canal, status)."""
    entregues = 0
    falhas = 0
    reagendadas = 0
    for _, status in entregas:
        if status == "Entregue":
            entregues += 1
        elif status == "Falhou":
            falhas += 1
        elif status == "Reagendada":
            reagendadas += 1
    total = entregues + falhas + reagendadas
    if total == 0:
        return "Nenhuma entrega hoje."
    taxa = round(100 * entregues / total)
    linhas = [f"Entregas do dia: {total}"]
    linhas.append(f"Entregues: {entregues} ({taxa}%)")
    linhas.append(f"Falhas: {falhas}")
    linhas.append(f"Reagendadas: {reagendadas}")
    linhas.append(f"Canais: {', '.join(_canais(entregas))}")
    return "\n".join(linhas)
