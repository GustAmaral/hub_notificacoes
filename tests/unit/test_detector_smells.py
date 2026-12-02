"""Testes do detector de code smells (pipeline F5, item 2): uma seção por regra."""

import ast
import json

import pytest

from tools.detectar_smells import main as cli
from tools.detector_smells import Limiares, analisar_fontes, carregar_limiares
from tools.detector_smells.regra_god_class import lcom_hs

LIM = Limiares()


def achar(fontes, smell=None, lim=LIM):
    return [o for o in analisar_fontes(fontes, lim) if smell in (None, o.smell)]


def metodos_independentes(n, nome="Deus"):
    corpo = "".join(f"    def m{i}(self):\n        self.a{i} = {i}\n        return self.a{i}\n" for i in range(n))
    return f"class {nome}:\n{corpo}"


def importadores(qtd, nome="Deus"):
    return {f"uso{i}.py": f"from god import {nome}\nx = {nome}()\n" for i in range(qtd)}


# ----------------------------- God Class -----------------------------------
def test_god_class_exige_loc_lcom_e_fan_in_altos():
    fontes = {"god.py": metodos_independentes(30), **importadores(3)}
    achados = achar(fontes, "god_class")
    assert len(achados) == 1
    assert achados[0].simbolo == "Deus"
    assert set(achados[0].metricas) == {"loc", "hs_lcom", "fan_in"}


def test_god_class_nao_e_reportada_com_fan_in_baixo():
    assert achar({"god.py": metodos_independentes(30), **importadores(2)}, "god_class") == []


def test_god_class_nao_e_reportada_quando_pequena():
    assert achar({"god.py": metodos_independentes(5), **importadores(4)}, "god_class") == []


def test_god_class_nao_e_reportada_quando_coesa():
    metodos = "".join(f"    def m{i}(self):\n        return self.a + self.b + self.c\n" for i in range(40))
    coesa = f"class Coesa:\n    def __init__(self):\n        self.a = self.b = self.c = 1\n{metodos}"
    assert achar({"god.py": coesa.replace("Coesa", "Deus"), **importadores(4)}, "god_class") == []


def test_lcom_hs_vai_de_zero_a_um():
    independentes = ast.parse(metodos_independentes(4)).body[0]
    coesa = ast.parse(
        "class C:\n    def a(self):\n        return self.x + self.y\n    def b(self):\n        return self.x + self.y\n"
    ).body[0]
    assert lcom_hs(independentes) == pytest.approx(1.0)
    assert lcom_hs(coesa) == pytest.approx(0.0)


# --------------------------- Código Duplicado -------------------------------
def funcao(nome, var="x", constante=10):
    return (
        f"def {nome}({var}):\n"
        f"    resultado = []\n"
        f"    for item in {var}:\n"
        f"        if item > {constante}:\n"
        f"            resultado.append(item * 2)\n"
        f"    return resultado\n"
    )


def test_detecta_clone_tipo_2_com_nomes_e_literais_diferentes():
    achados = achar({"a.py": funcao("dobrar", "xs", 10), "b.py": funcao("duplicar", "valores", 99)}, "codigo_duplicado")
    assert len(achados) == 1
    assert "dobrar" in achados[0].simbolo and "duplicar" in achados[0].simbolo


def test_nao_reporta_funcoes_de_estrutura_diferente():
    outra = "def soma(xs):\n    t = 0\n    for x in xs:\n        t += x\n    if t > 3:\n        t = 3\n    return t\n"
    assert achar({"a.py": funcao("dobrar"), "b.py": outra}, "codigo_duplicado") == []


def test_ignora_funcoes_pequenas_e_docstrings():
    pequena = "def a(x):\n    return x + 1\n\ndef b(y):\n    return y + 2\n"
    assert achar({"a.py": pequena}, "codigo_duplicado") == []


def test_titulo_do_duplicado_nao_depende_da_ordem_dos_arquivos():
    t1 = achar({"a.py": funcao("f1"), "b.py": funcao("f2")}, "codigo_duplicado")[0].titulo
    t2 = achar({"b.py": funcao("f2"), "a.py": funcao("f1")}, "codigo_duplicado")[0].titulo
    assert t1 == t2


# ---------------------------- Variáveis Globais -----------------------------
def test_detecta_instrucao_global():
    fonte = "contador = 0\n\ndef incrementa():\n    global contador\n    contador += 1\n"
    achados = achar({"g.py": fonte}, "variavel_global")
    assert [o.simbolo for o in achados] == ["contador"]


def test_detecta_estrutura_mutavel_de_modulo_alterada_em_funcao():
    fonte = "cache = {}\nfila = []\n\ndef guarda(k, v):\n    cache[k] = v\n    fila.append(k)\n"
    assert {o.simbolo for o in achar({"g.py": fonte}, "variavel_global")} == {"cache", "fila"}


def test_nao_reporta_constante_nem_all_nem_estrutura_nao_alterada():
    fonte = '__all__ = ["a", "b"]\nPADROES = [1, 2, 3]\n\ndef le():\n    return PADROES[0]\n'
    assert achar({"g.py": fonte}, "variavel_global") == []


# ------------------------------ Objetos Mutáveis ----------------------------
@pytest.mark.parametrize("decorador", ["@dataclass", "@dataclass()", "@dataclass(order=True)", "@dataclass(frozen=False)"])
def test_dataclass_nao_congelada_e_reportada(decorador):
    fonte = f"from dataclasses import dataclass\n\n{decorador}\nclass P:\n    x: int\n"
    assert [o.simbolo for o in achar({"p.py": fonte}, "objeto_mutavel")] == ["P"]


def test_dataclass_congelada_e_classe_comum_nao_sao_reportadas():
    fonte = "from dataclasses import dataclass\n\n@dataclass(frozen=True)\nclass P:\n    x: int\n\nclass Q:\n    pass\n"
    assert achar({"p.py": fonte}, "objeto_mutavel") == []


# ------------------------------- Métodos Longos -----------------------------
def funcao_com_linhas(n):
    return "def f():\n" + "".join(f"    x{i} = {i}\n" for i in range(n)) + "    return 0\n"


def test_metodo_com_mais_de_20_linhas_e_reportado_e_com_20_nao():
    assert len(achar({"m.py": funcao_com_linhas(20)}, "metodo_longo")) == 1  # def + 20 + return = 22 linhas
    assert achar({"m.py": funcao_com_linhas(18)}, "metodo_longo") == []  # def + 18 + return = 20 linhas


def test_linhas_em_branco_comentarios_e_docstring_nao_contam():
    fonte = 'def f():\n    """Doc\n    longa\n    demais."""\n' + "\n    # comentário\n" * 30 + "    return 1\n"
    assert achar({"m.py": fonte}, "metodo_longo") == []


def test_metodo_aninhado_usa_nome_qualificado():
    fonte = "class A:\n    def m(self):\n" + "".join(f"        x{i} = {i}\n" for i in range(25))
    assert achar({"m.py": fonte}, "metodo_longo")[0].simbolo == "A.m"


# ----------------------------- Muitos Parâmetros ----------------------------
def test_mais_de_4_parametros_sem_contar_self():
    cinco = "class A:\n    def m(self, a, b, c, d, e):\n        pass\n"
    quatro = "class A:\n    def m(self, a, b, c, d):\n        pass\n"
    assert [o.simbolo for o in achar({"p.py": cinco}, "muitos_parametros")] == ["A.m"]
    assert achar({"p.py": quatro}, "muitos_parametros") == []


def test_parametros_somente_nomeados_tambem_contam():
    fonte = "def f(*, a, b, c, d, e):\n    pass\n"
    assert len(achar({"p.py": fonte}, "muitos_parametros")) == 1


# ------------------------------ Configuração e CLI --------------------------
def test_limiares_do_json_sobrepoem_o_padrao(tmp_path):
    arq = tmp_path / "l.json"
    arq.write_text(json.dumps({"parametros_max": 1}))
    lim = carregar_limiares(arq)
    assert lim.parametros_max == 1 and lim.metodo_longo_max_linhas == LIM.metodo_longo_max_linhas


def test_chave_desconhecida_no_json_e_erro(tmp_path):
    arq = tmp_path / "l.json"
    arq.write_text(json.dumps({"inexistente": 1}))
    with pytest.raises(ValueError):
        carregar_limiares(arq)


def test_regras_ativas_filtram_a_deteccao():
    fonte = "def f(a, b, c, d, e):\n    pass\n"
    assert achar({"p.py": fonte}, lim=Limiares(regras_ativas=("metodo_longo",))) == []
    assert len(achar({"p.py": fonte}, lim=Limiares(regras_ativas=("muitos_parametros",)))) == 1


def test_titulos_seguem_o_padrao_estavel():
    ocorrencia = achar({"src/p.py": "def f(a, b, c, d, e):\n    pass\n"})[0]
    assert ocorrencia.titulo == "Muitos Parâmetros: f (src/p.py)"


def test_cli_escreve_json_com_titulo(tmp_path):
    (tmp_path / "p.py").write_text("def f(a, b, c, d, e):\n    pass\n")
    saida = tmp_path / "out.json"
    assert cli([str(tmp_path), "--saida", str(saida)]) == 0
    dados = json.loads(saida.read_text())
    assert dados[0]["smell"] == "muitos_parametros" and dados[0]["titulo"].startswith("Muitos Parâmetros: f")
