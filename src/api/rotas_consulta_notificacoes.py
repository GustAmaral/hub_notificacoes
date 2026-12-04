"""Consulta de notificações pelo painel: GET /notificacoes e GET /notificacoes/{id} (#80, #81).

Exigem a sessão do administrador. O POST /notificacoes, das aplicações
clientes, continua em `rotas_notificacoes` e usa a API Key. O destino só
sai mascarado e a chave só pelo prefixo (RNF03).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from src.api.sessao import exigir_sessao
from src.application.consulta_notificacoes import (
    ConsultaNotificacoes,
    EntregaDetalhada,
    NotificacaoNaoEncontradaErro,
    NotificacaoResumo,
)
from src.application.mascaramento import mascarar_destino
from src.domain.entidades import Tentativa
from src.domain.entrega import Entrega, EstadoEntrega
from src.infrastructure.repositorio_notificacoes import FiltroNotificacoes

router = APIRouter(prefix="/notificacoes", tags=["consulta de notificações"], dependencies=[Depends(exigir_sessao)])


class FiltroQuery(BaseModel):
    """Query string da lista (Q01)."""

    aplicacao_id: Optional[str] = None
    canal: Optional[str] = None
    status: Optional[EstadoEntrega] = Field(default=None, description="Estado de alguma entrega da notificação")
    de: Optional[date] = Field(default=None, description="Primeiro dia (UTC), inclusive")
    ate: Optional[date] = Field(default=None, description="Último dia (UTC), inclusive")
    pagina: int = Field(default=1, ge=1)
    por_pagina: int = Field(default=20, ge=1, le=100)

    def para_filtro(self) -> FiltroNotificacoes:
        canal = (self.canal or "").strip().lower() or None
        return FiltroNotificacoes(aplicacao_id=self.aplicacao_id or None, canal=canal, estado=self.status,
                                  de=self.de, ate=self.ate, pagina=self.pagina, por_pagina=self.por_pagina)


class EntregaResponse(BaseModel):
    id: str
    canal: str
    destino_mascarado: str
    estado: str
    tentativas: int
    ultimo_erro: Optional[str]
    proxima_tentativa_em: Optional[datetime]
    atualizada_em: datetime

    @classmethod
    def de_entrega(cls, entrega: Entrega) -> "EntregaResponse":
        return cls(id=entrega.id, canal=entrega.rota.canal, destino_mascarado=mascarar_destino(entrega.rota.destino),
                   estado=entrega.estado.value, tentativas=entrega.tentativas, ultimo_erro=entrega.ultimo_erro,
                   proxima_tentativa_em=entrega.proxima_tentativa_em, atualizada_em=entrega.atualizada_em)


class NotificacaoResumoResponse(BaseModel):
    id: str
    aplicacao_id: Optional[str]
    aplicacao_nome: str
    chave_prefixo: str
    tipo: str
    conteudo: str
    estado: Optional[str]
    tentativas: int
    criada_em: str
    entregas: List[EntregaResponse]

    @classmethod
    def de_resumo(cls, resumo: NotificacaoResumo) -> "NotificacaoResumoResponse":
        n = resumo.notificacao
        return cls(id=n.id, aplicacao_id=n.aplicacao_id, aplicacao_nome=resumo.aplicacao_nome, chave_prefixo=n.api_key,
                   tipo=n.tipo, conteudo=n.conteudo, estado=resumo.estado.value if resumo.estado else None,
                   tentativas=resumo.tentativas, criada_em=n.criada_em,
                   entregas=[EntregaResponse.de_entrega(e) for e in resumo.entregas])


class PaginaNotificacoesResponse(BaseModel):
    itens: List[NotificacaoResumoResponse]
    total: int
    pagina: int
    por_pagina: int


class TentativaResponse(BaseModel):
    id: str
    status: str
    latencia_ms: float
    erro: Optional[str]
    timestamp: str

    @classmethod
    def de_tentativa(cls, tentativa: Tentativa) -> "TentativaResponse":
        return cls(id=tentativa.id, status=tentativa.status.value, latencia_ms=round(tentativa.latencia_ms, 1),
                   erro=tentativa.erro, timestamp=tentativa.timestamp)


class EntregaDetalhadaResponse(EntregaResponse):
    historico: List[TentativaResponse]

    @classmethod
    def de_detalhada(cls, detalhada: EntregaDetalhada) -> "EntregaDetalhadaResponse":
        base = EntregaResponse.de_entrega(detalhada.entrega).model_dump()
        return cls(**base, historico=[TentativaResponse.de_tentativa(t) for t in detalhada.tentativas])


class NotificacaoDetalhadaResponse(NotificacaoResumoResponse):
    entregas: List[EntregaDetalhadaResponse]


def obter_consulta(request: Request) -> ConsultaNotificacoes:
    return request.app.state.consulta_notificacoes


@router.get("", response_model=PaginaNotificacoesResponse,
            summary="Notificações com filtros e paginação, das mais novas para as mais antigas",
            responses={401: {"description": "Sessão ausente ou expirada"}})
def listar(
    consulta_query: Annotated[FiltroQuery, Query()],
    consulta: ConsultaNotificacoes = Depends(obter_consulta),
) -> PaginaNotificacoesResponse:
    try:
        pagina = consulta.listar(consulta_query.para_filtro())
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    itens = [NotificacaoResumoResponse.de_resumo(item) for item in pagina.itens]
    return PaginaNotificacoesResponse(itens=itens, total=pagina.total, pagina=pagina.pagina, por_pagina=pagina.por_pagina)


@router.get("/{id_notificacao}", response_model=NotificacaoDetalhadaResponse,
            summary="Uma notificação com as entregas e as tentativas de cada entrega",
            responses={401: {"description": "Sessão ausente ou expirada"}, 404: {"description": "Não encontrada"}})
def detalhar(id_notificacao: str, consulta: ConsultaNotificacoes = Depends(obter_consulta)) -> NotificacaoDetalhadaResponse:
    try:
        detalhe = consulta.detalhar(id_notificacao)
    except NotificacaoNaoEncontradaErro as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    resumo = NotificacaoResumoResponse.de_resumo(detalhe.resumo).model_dump(exclude={"entregas"})
    entregas = [EntregaDetalhadaResponse.de_detalhada(d) for d in detalhe.entregas]
    return NotificacaoDetalhadaResponse(**resumo, entregas=entregas)
