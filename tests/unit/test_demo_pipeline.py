"""Testes do código da demonstração do pipeline (seminário INF323)."""

from src.application import demo_pipeline as demo


def test_demo_rotulo_de_status_conhecido():
    assert demo.rotulo_do_status("Entregue") == "entregue"


def test_demo_rotulo_de_status_desconhecido():
    assert demo.rotulo_do_status("Xyz") == "desconhecido"
