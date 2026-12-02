"""Código da demonstração ao vivo do pipeline (seminário INF323).

Não faz parte do produto: sai com `bash tools/demo_pipeline.sh limpar` depois da apresentação.
"""

ROTULOS = {"Entregue": "entregue", "Falhou": "falhou", "Reagendada": "reagendada"}

def rotulo_do_status(status: str) -> str:
    """Texto curto mostrado no painel para um status de entrega."""
    return ROTULOS.get(status, "desconhecido").upper()
