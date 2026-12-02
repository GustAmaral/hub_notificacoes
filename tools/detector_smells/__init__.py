"""Detector de code smells por análise estática (módulo ast).

Cada regra segue a estratégia de detecção da disciplina: sintomas medidos por
métricas, comparados com limiares e combinados com AND/OR.
"""

from tools.detector_smells.analisador import REGRAS, analisar_diretorio, analisar_fontes
from tools.detector_smells.limiares import Limiares, carregar_limiares
from tools.detector_smells.modelo import Ocorrencia

__all__ = ["REGRAS", "Limiares", "Ocorrencia", "analisar_diretorio", "analisar_fontes", "carregar_limiares"]
