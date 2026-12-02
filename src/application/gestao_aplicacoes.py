"""Casos de uso do cadastro de aplicações (UC02, RF10, #69).

Listar com busca, status e paginação; criar, editar, ativar e desativar.
Cada aplicação da lista vem com a contagem de chaves ativas, lida do
repositório de API Keys. Desativar a aplicação invalida as suas chaves
(regra da entidade Aplicacao); as chaves não são revogadas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from src.domain.aplicacao import Aplicacao
from src.domain.excecoes import HubNotificacoesErro
from src.infrastructure.repositorio_api_keys import RepositorioApiKeys
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoes


class AplicacaoNaoEncontradaErro(HubNotificacoesErro):
    """Não existe aplicação com o id informado (404)."""


@dataclass(frozen=True)
class FiltroAplicacoes:
    """Busca por trecho do nome, status (None = todas) e página (começa em 1)."""

    busca: str = ""
    ativa: Optional[bool] = None
    pagina: int = 1
    por_pagina: int = 20


@dataclass(frozen=True)
class DadosAplicacao:
    """Campos do formulário de cadastro e edição (E03)."""

    nome: str
    descricao: str = ""
    ativa: bool = True


@dataclass(frozen=True)
class AplicacaoResumo:
    """Linha da lista (E02): a aplicação e quantas chaves ativas ela tem."""

    aplicacao: Aplicacao
    chaves_ativas: int


@dataclass(frozen=True)
class PaginaAplicacoes:
    itens: Tuple[AplicacaoResumo, ...]
    total: int
    pagina: int
    por_pagina: int


class GestaoAplicacoes:
    """Cadastro de aplicações sobre os repositórios de aplicações e de chaves."""

    def __init__(self, aplicacoes: RepositorioAplicacoes, chaves: RepositorioApiKeys) -> None:
        self._aplicacoes = aplicacoes
        self._chaves = chaves

    def listar(self, filtro: FiltroAplicacoes) -> PaginaAplicacoes:
        encontradas = self._aplicacoes.listar(busca=filtro.busca, ativa=filtro.ativa)
        inicio = (filtro.pagina - 1) * filtro.por_pagina
        pagina = encontradas[inicio : inicio + filtro.por_pagina]
        itens = tuple(AplicacaoResumo(a, self.chaves_ativas(a.id)) for a in pagina)
        return PaginaAplicacoes(itens, len(encontradas), filtro.pagina, filtro.por_pagina)

    def buscar(self, id_aplicacao: str) -> AplicacaoResumo:
        aplicacao = self._obter(id_aplicacao)
        return AplicacaoResumo(aplicacao, self.chaves_ativas(aplicacao.id))

    def criar(self, dados: DadosAplicacao) -> AplicacaoResumo:
        aplicacao = Aplicacao.nova(dados.nome, dados.descricao)
        if not dados.ativa:
            aplicacao = aplicacao.desativar()
        self._aplicacoes.salvar(aplicacao)
        return AplicacaoResumo(aplicacao, 0)

    def editar(self, id_aplicacao: str, dados: DadosAplicacao) -> AplicacaoResumo:
        aplicacao = self._obter(id_aplicacao).editar(dados.nome, dados.descricao)
        aplicacao = aplicacao.ativar() if dados.ativa else aplicacao.desativar()
        return self._gravar(aplicacao)

    def ativar(self, id_aplicacao: str) -> AplicacaoResumo:
        return self._gravar(self._obter(id_aplicacao).ativar())

    def desativar(self, id_aplicacao: str) -> AplicacaoResumo:
        return self._gravar(self._obter(id_aplicacao).desativar())

    def chaves_ativas(self, id_aplicacao: str) -> int:
        """Chaves não revogadas e dentro da validade (independe de a aplicação estar ativa)."""
        return sum(1 for chave in self._chaves.listar(aplicacao_id=id_aplicacao) if chave.pode_autenticar())

    def _obter(self, id_aplicacao: str) -> Aplicacao:
        aplicacao = self._aplicacoes.buscar_por_id(id_aplicacao)
        if aplicacao is None:
            raise AplicacaoNaoEncontradaErro(f"Aplicação não encontrada: {id_aplicacao!r}")
        return aplicacao

    def _gravar(self, aplicacao: Aplicacao) -> AplicacaoResumo:
        self._aplicacoes.salvar(aplicacao)
        return AplicacaoResumo(aplicacao, self.chaves_ativas(aplicacao.id))

