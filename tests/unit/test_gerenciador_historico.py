"""Testes da consulta de histórico e estatísticas [RF13, RF14]."""

import pytest

from src.application.gerenciador_historico import GerenciadorHistorico
from src.domain.entidades import StatusTentativa, Tentativa
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria


@pytest.fixture
def historico():
    repo = RepositorioTentativasEmMemoria()
    repo.salvar(Tentativa.registrar_sucesso("discord", "d1", 10.0))
    repo.salvar(Tentativa.registrar_sucesso("discord", "d2", 30.0))
    repo.salvar(Tentativa.registrar_falha("email", "e1", 20.0, "timeout"))
    return GerenciadorHistorico(repo)


def test_rf13_filtra_por_canal(historico):
    assert [t.destino for t in historico.por_canal("discord")] == ["d1", "d2"]


def test_rf13_filtra_falhas_e_entregues(historico):
    assert len(historico.falhas()) == 1
    assert len(historico.entregues()) == 2
    assert historico.falhas()[0].status == StatusTentativa.FALHOU


def test_rf14_totais_por_canal(historico):
    assert historico.total() == 3
    assert historico.total_por_canal() == {"discord": 2, "email": 1}
    assert historico.canal_mais_usado() == "discord"


def test_rf14_taxa_de_sucesso_e_latencias(historico):
    assert historico.taxa_sucesso() == pytest.approx(2 / 3)
    assert historico.latencia_media() == pytest.approx(20.0)
    assert historico.latencia_maxima() == 30.0


def test_rf14_historico_vazio():
    vazio = GerenciadorHistorico(RepositorioTentativasEmMemoria())
    assert vazio.taxa_sucesso() == 0.0
    assert vazio.latencia_media() == 0.0
    assert vazio.canal_mais_usado() is None


def test_rf13_exporta_csv_com_cabecalho(historico):
    linhas = historico.exportar_csv().strip().splitlines()
    assert linhas[0] == "id,canal,destino,status,latencia_ms,erro"
    assert len(linhas) == 4
    assert "timeout" in linhas[3]


def test_rf14_relatorio_resumido(historico):
    relatorio = historico.relatorio_resumido()
    assert "Total: 3" in relatorio
    assert "Canal mais usado: discord" in relatorio
