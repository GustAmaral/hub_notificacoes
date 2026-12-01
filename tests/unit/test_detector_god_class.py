"""Testes do detector de God Class (pipeline F5, item 2)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from detectar_god_class import Limites, analisar_diretorio, analisar_fonte  # noqa: E402

CLASSE_PEQUENA = "class A:\n    def f(self):\n        self.x = 1\n"


def _classe_com_metodos(n: int) -> str:
    corpo = "".join(f"    def m{i}(self):\n        pass\n" for i in range(n))
    return f"class Grande:\n{corpo}"


def test_classe_pequena_nao_e_reportada():
    assert analisar_fonte(CLASSE_PEQUENA, "a.py", Limites()) == []


def test_detecta_excesso_de_metodos():
    achados = analisar_fonte(_classe_com_metodos(16), "g.py", Limites())
    assert len(achados) == 1
    assert achados[0].classe == "Grande"
    assert achados[0].metodos == 16
    assert "16 métodos" in achados[0].motivos[0]


def test_limite_exato_nao_e_reportado():
    assert analisar_fonte(_classe_com_metodos(15), "g.py", Limites()) == []


def test_detecta_excesso_de_atributos():
    atribs = "".join(f"        self.a{i} = {i}\n" for i in range(11))
    fonte = f"class C:\n    def __init__(self):\n{atribs}"
    achados = analisar_fonte(fonte, "c.py", Limites())
    assert achados and achados[0].atributos == 11


def test_detecta_excesso_de_linhas_com_limite_customizado():
    achados = analisar_fonte(_classe_com_metodos(3), "g.py", Limites(max_linhas=5))
    assert achados and "linhas" in achados[0].motivos[0]


def test_titulo_e_estavel_para_deduplicar_issues():
    achado = analisar_fonte(_classe_com_metodos(16), "src/g.py", Limites())[0]
    assert achado.titulo == "God Class: Grande (src/g.py)"


def test_codigo_atual_do_projeto_nao_tem_god_class_com_limites_padrao():
    raiz = Path(__file__).resolve().parents[2] / "src"
    assert analisar_diretorio(raiz, Limites()) == []
