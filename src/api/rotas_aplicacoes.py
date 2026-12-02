"""Rotas do cadastro de aplicações: /aplicacoes (UC02, RF10, #69).

Todas exigem a sessão do administrador. Erros de domínio viram HTTP:
nome repetido 409, aplicação inexistente 404 e campo inválido 422.
O contrato está em docs/API.md.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel

from src.api.sessao import exigir_sessao
from src.application.gestao_aplicacoes import (
    AplicacaoNaoEncontradaErro,
    AplicacaoResumo,
    DadosAplicacao,
    FiltroAplicacoes,
    GestaoAplicacoes,
)
from src.domain.aplicacao import NomeDeAplicacaoJaExisteErro

router = APIRouter(prefix="/aplicacoes", tags=["aplicações"], dependencies=[Depends(exigir_sessao)])

RESPOSTAS: Dict[int | str, Dict[str, Any]] = {
    401: {"description": "Sessão ausente ou expirada"},
    404: {"description": "Aplicação não encontrada"},
}


class StatusAplicacao(str, Enum):
    ativa = "ativa"
    inativa = "inativa"


class AplicacaoRequest(BaseModel):
    nome: str
    descricao: str = ""
    ativa: bool = True


class AplicacaoResponse(BaseModel):
    id: str
    nome: str
    descricao: str
    ativa: bool
    criada_em: str
    chaves_ativas: int

    @classmethod
    def de_resumo(cls, resumo: AplicacaoResumo) -> "AplicacaoResponse":
        a = resumo.aplicacao
        return cls(id=a.id, nome=a.nome, descricao=a.descricao, ativa=a.ativa,
                   criada_em=a.criada_em, chaves_ativas=resumo.chaves_ativas)


class PaginaAplicacoesResponse(BaseModel):
    itens: List[AplicacaoResponse]
    total: int
    pagina: int
    por_pagina: int


def obter_gestao(request: Request) -> GestaoAplicacoes:
    return request.app.state.gestao_aplicacoes


def filtro_da_consulta(
    busca: str = Query(default="", max_length=80),
    status_aplicacao: Optional[StatusAplicacao] = Query(default=None, alias="status"),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
) -> FiltroAplicacoes:
    ativa = None if status_aplicacao is None else status_aplicacao is StatusAplicacao.ativa
    return FiltroAplicacoes(busca=busca, ativa=ativa, pagina=pagina, por_pagina=por_pagina)


def _executar(acao: Callable[[], AplicacaoResumo]) -> AplicacaoResponse:
    """Roda a ação e traduz os erros de domínio para HTTP."""
    try:
        return AplicacaoResponse.de_resumo(acao())
    except AplicacaoNaoEncontradaErro as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except NomeDeAplicacaoJaExisteErro as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


def _dados(corpo: AplicacaoRequest) -> DadosAplicacao:
    return DadosAplicacao(nome=corpo.nome, descricao=corpo.descricao, ativa=corpo.ativa)


@router.get("", response_model=PaginaAplicacoesResponse, summary="Lista aplicações com busca, status e paginação",
            responses={401: RESPOSTAS[401]})
def listar(
    filtro: FiltroAplicacoes = Depends(filtro_da_consulta),
    gestao: GestaoAplicacoes = Depends(obter_gestao),
) -> PaginaAplicacoesResponse:
    pagina = gestao.listar(filtro)
    itens = [AplicacaoResponse.de_resumo(item) for item in pagina.itens]
    return PaginaAplicacoesResponse(itens=itens, total=pagina.total, pagina=pagina.pagina, por_pagina=pagina.por_pagina)


@router.get("/{id_aplicacao}", response_model=AplicacaoResponse, summary="Uma aplicação", responses=RESPOSTAS)
def detalhar(id_aplicacao: str, gestao: GestaoAplicacoes = Depends(obter_gestao)) -> AplicacaoResponse:
    return _executar(lambda: gestao.buscar(id_aplicacao))


@router.post("", response_model=AplicacaoResponse, status_code=status.HTTP_201_CREATED,
             summary="Cadastra uma aplicação", responses={**RESPOSTAS, 409: {"description": "Nome já existe"}})
def criar(corpo: AplicacaoRequest, gestao: GestaoAplicacoes = Depends(obter_gestao)) -> AplicacaoResponse:
    return _executar(lambda: gestao.criar(_dados(corpo)))


@router.put("/{id_aplicacao}", response_model=AplicacaoResponse, summary="Edita nome, descrição e status",
            responses={**RESPOSTAS, 409: {"description": "Nome já existe"}})
def editar(id_aplicacao: str, corpo: AplicacaoRequest,
           gestao: GestaoAplicacoes = Depends(obter_gestao)) -> AplicacaoResponse:
    return _executar(lambda: gestao.editar(id_aplicacao, _dados(corpo)))


@router.post("/{id_aplicacao}/ativar", response_model=AplicacaoResponse, summary="Ativa a aplicação",
             responses=RESPOSTAS)
def ativar(id_aplicacao: str, gestao: GestaoAplicacoes = Depends(obter_gestao)) -> AplicacaoResponse:
    return _executar(lambda: gestao.ativar(id_aplicacao))


@router.post("/{id_aplicacao}/desativar", response_model=AplicacaoResponse,
             summary="Desativa a aplicação; as chaves dela deixam de autenticar", responses=RESPOSTAS)
def desativar(id_aplicacao: str, gestao: GestaoAplicacoes = Depends(obter_gestao)) -> AplicacaoResponse:
    return _executar(lambda: gestao.desativar(id_aplicacao))
