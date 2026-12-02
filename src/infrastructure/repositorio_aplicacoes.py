"""Repositório de aplicações cliente (épico 3, #68).

Contrato e versão em memória, no mesmo padrão dos outros repositórios.
O repositório garante o nome único (sem diferenciar maiúsculas); a versão
em banco (SQLAlchemy) segue o mesmo contrato e entra com o #62.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.domain.aplicacao import Aplicacao, NomeDeAplicacaoJaExisteErro, normalizar_nome


class RepositorioAplicacoes:
    """Contrato do repositório de aplicações."""

    def salvar(self, aplicacao: Aplicacao) -> None:  # pragma: no cover - contrato
        """Grava uma aplicação nova ou atualiza uma existente (pelo id).

        Levanta NomeDeAplicacaoJaExisteErro se outra aplicação já usa o nome.
        """
        raise NotImplementedError

    def buscar_por_id(self, id_aplicacao: str) -> Optional[Aplicacao]:  # pragma: no cover - contrato
        raise NotImplementedError

    def listar(self, busca: Optional[str] = None, ativa: Optional[bool] = None) -> List[Aplicacao]:  # pragma: no cover
        """Aplicações em ordem alfabética, filtradas por trecho do nome e por status."""
        raise NotImplementedError


class RepositorioAplicacoesEmMemoria(RepositorioAplicacoes):
    """Aplicações guardadas em memória, indexadas pelo id."""

    def __init__(self) -> None:
        self._por_id: Dict[str, Aplicacao] = {}

    def salvar(self, aplicacao: Aplicacao) -> None:
        if any(
            outra.id != aplicacao.id and outra.nome_normalizado == aplicacao.nome_normalizado
            for outra in self._por_id.values()
        ):
            raise NomeDeAplicacaoJaExisteErro(f"Já existe uma aplicação chamada {aplicacao.nome!r}")
        self._por_id[aplicacao.id] = aplicacao

    def buscar_por_id(self, id_aplicacao: str) -> Optional[Aplicacao]:
        return self._por_id.get(id_aplicacao)

    def listar(self, busca: Optional[str] = None, ativa: Optional[bool] = None) -> List[Aplicacao]:
        trecho = normalizar_nome(busca or "")
        encontradas = [
            aplicacao
            for aplicacao in self._por_id.values()
            if trecho in aplicacao.nome_normalizado and ativa in (None, aplicacao.ativa)
        ]
        return sorted(encontradas, key=lambda aplicacao: aplicacao.nome_normalizado)
