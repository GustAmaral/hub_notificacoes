"""Rotas das API Keys: /api-keys (UC03, RF11, RN06, #72).

Todas exigem a sessão do administrador. A chave em claro sai só na
resposta do POST, com `Cache-Control: no-store`, e nunca mais: a lista e
a revogação mostram apenas o prefixo. O hash nunca sai da API.
"""

from __future__ import annotations

from datetime import date, datetime, time, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, TypeVar

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from src.api.sessao import exigir_sessao
from src.application.gestao_api_keys import (
    ApiKeyNaoEncontradaErro,
    AplicacaoInativaErro,
    ChaveListada,
    GestaoApiKeys,
    PedidoDeChave,
)
from src.application.gestao_aplicacoes import AplicacaoNaoEncontradaErro
from src.domain.api_key import LIMITE_PADRAO_POR_MINUTO

router = APIRouter(prefix="/api-keys", tags=["API Keys"], dependencies=[Depends(exigir_sessao)])

RESPOSTAS: Dict[int | str, Dict[str, Any]] = {
    401: {"description": "Sessão ausente ou expirada"},
    404: {"description": "Chave ou aplicação não encontrada"},
}
STATUS_POR_ERRO = {
    ApiKeyNaoEncontradaErro: status.HTTP_404_NOT_FOUND,
    AplicacaoNaoEncontradaErro: status.HTTP_404_NOT_FOUND,
    AplicacaoInativaErro: status.HTTP_409_CONFLICT,
    ValueError: 422,
}
T = TypeVar("T")


class StatusChave(str, Enum):
    ativa = "ativa"
    expirada = "expirada"
    revogada = "revogada"


class GerarChaveRequest(BaseModel):
    aplicacao_id: str
    canais: List[str] = Field(min_length=1)
    limite_por_minuto: int = LIMITE_PADRAO_POR_MINUTO
    expira_em: Optional[date] = Field(default=None, description="Último dia de validade (vale até 23:59:59 UTC)")


class ApiKeyResponse(BaseModel):
    id: str
    prefixo: str
    aplicacao_id: str
    aplicacao_nome: str
    status: str
    canais: List[str]
    limite_por_minuto: int
    expira_em: Optional[datetime]
    ultimo_uso: Optional[datetime]
    criada_em: datetime
    revogada_em: Optional[datetime]

    @classmethod
    def de_listada(cls, linha: ChaveListada) -> "ApiKeyResponse":
        chave, politica = linha.api_key, linha.api_key.politica
        return cls(
            id=chave.id, prefixo=chave.prefixo, aplicacao_id=chave.aplicacao_id, aplicacao_nome=linha.aplicacao_nome,
            status=linha.status, canais=sorted(politica.canais), limite_por_minuto=politica.limite_por_minuto,
            expira_em=politica.expira_em, ultimo_uso=chave.ultimo_uso, criada_em=chave.criada_em,
            revogada_em=chave.revogada_em,
        )


class ChaveGeradaResponse(ApiKeyResponse):
    chave: str = Field(description="Chave em claro. Exibida só nesta resposta (RN06)")


def obter_gestao(request: Request) -> GestaoApiKeys:
    return request.app.state.gestao_api_keys


def _executar(acao: Callable[[], T]) -> T:
    """Roda a ação e traduz os erros de domínio para HTTP."""
    try:
        return acao()
    except tuple(STATUS_POR_ERRO) as exc:
        codigo = next(c for tipo, c in STATUS_POR_ERRO.items() if isinstance(exc, tipo))
        raise HTTPException(codigo, detail=str(exc)) from exc


def _fim_do_dia(dia: Optional[date]) -> Optional[datetime]:
    return None if dia is None else datetime.combine(dia, time(23, 59, 59), tzinfo=timezone.utc)


def _pedido(corpo: GerarChaveRequest) -> PedidoDeChave:
    return PedidoDeChave(aplicacao_id=corpo.aplicacao_id, canais=frozenset(corpo.canais),
                         limite_por_minuto=corpo.limite_por_minuto, expira_em=_fim_do_dia(corpo.expira_em))


@router.post("", response_model=ChaveGeradaResponse, status_code=status.HTTP_201_CREATED,
             summary="Gera uma API Key; a chave em claro só aparece nesta resposta",
             responses={**RESPOSTAS, 409: {"description": "Aplicação inativa"}})
def gerar(corpo: GerarChaveRequest, response: Response,
          gestao: GestaoApiKeys = Depends(obter_gestao)) -> ChaveGeradaResponse:
    gerada, nome = _executar(lambda: gestao.gerar(_pedido(corpo)))
    response.headers["Cache-Control"] = "no-store"
    linha = ChaveListada(gerada.api_key, nome, gerada.api_key.status())
    return ChaveGeradaResponse(**ApiKeyResponse.de_listada(linha).model_dump(), chave=gerada.chave_em_claro)


@router.get("", response_model=List[ApiKeyResponse], summary="Lista as chaves, das mais novas para as mais antigas",
            responses={401: RESPOSTAS[401]})
def listar(
    aplicacao_id: Optional[str] = None,
    status_chave: Optional[StatusChave] = Query(default=None, alias="status"),
    gestao: GestaoApiKeys = Depends(obter_gestao),
) -> List[ApiKeyResponse]:
    filtro = status_chave.value if status_chave else None
    return [ApiKeyResponse.de_listada(linha) for linha in gestao.listar(aplicacao_id, filtro)]


@router.post("/{id_chave}/revogar", response_model=ApiKeyResponse,
             summary="Revoga a chave para sempre (RN06)", responses=RESPOSTAS)
def revogar(id_chave: str, gestao: GestaoApiKeys = Depends(obter_gestao)) -> ApiKeyResponse:
    return ApiKeyResponse.de_listada(_executar(lambda: gestao.revogar(id_chave)))
