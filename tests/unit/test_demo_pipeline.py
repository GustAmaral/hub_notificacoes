"""Testes do código da demonstração do pipeline (seminário INF323)."""

from src.application import demo_pipeline as demo


def test_demo_rotulo_de_status_conhecido():
    assert demo.rotulo_do_status("Entregue") == "entregue"


def test_demo_rotulo_de_status_desconhecido():
    assert demo.rotulo_do_status("Xyz") == "desconhecido"

def test_demo_montar_aviso():
    aviso = demo.Aviso("Deploy", "versão nova no ar", "discord", "#geral", "alta")
    assert demo.montar_aviso(aviso) == "[!] Deploy: versão nova no ar (discord -> #geral)"

def test_demo_resumo_do_dia():
    resumo = demo.resumo_do_dia([("discord", "Entregue"), ("email", "Falhou"), ("discord", "Entregue")])
    assert resumo.splitlines() == [
        "Entregas do dia: 3", "Entregues: 2 (67%)", "Falhas: 1", "Reagendadas: 0", "Canais: discord, email",
    ]


def test_demo_resumo_do_dia_vazio():
    assert demo.resumo_do_dia([]) == "Nenhuma entrega hoje."
