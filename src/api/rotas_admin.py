"""Rotas administrativas de consulta: histórico e estatísticas (RF13, RF14).

Leem o mesmo repositório em que o envio grava as tentativas (via
`app.state.historico`, montado em `criar_app`) e seguem o contrato de
docs/API.md. O destino completo nunca sai daqui: só `destino_mascarado`.
"""

from __future__ import annotations

import os
import secrets
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel

from src.application.gerenciador_historico import GerenciadorHistorico
from src.application.mascaramento import mascarar_destino
from src.domain.entidades import StatusTentativa, Tentativa

router = APIRouter(tags=["administração"])


class EntregaResponse(BaseModel):
    id: str
    canal: str
    destino_mascarado: str
    status: str
    latencia_ms: float
    erro: Optional[str]
    timestamp: str

    @classmethod
    def de_tentativa(cls, tentativa: Tentativa) -> "EntregaResponse":
        return cls(
            id=tentativa.id,
            canal=tentativa.canal,
            destino_mascarado=mascarar_destino(tentativa.destino),
            status=tentativa.status.value,
            latencia_ms=round(tentativa.latencia_ms, 1),
            erro=tentativa.erro,
            timestamp=tentativa.timestamp,
        )


class EstatisticasResponse(BaseModel):
    total: int
    taxa_sucesso: float
    latencia_media_ms: float
    latencia_maxima_ms: float
    canal_mais_usado: Optional[str]
    total_por_canal: Dict[str, int]


def exigir_admin(x_admin_token: Optional[str] = Header(default=None)) -> None:
    """Exige o cabeçalho X-Admin-Token igual à variável ADMIN_TOKEN.

    Sem ADMIN_TOKEN configurada, todo acesso é negado (falha fechada).
    """
    esperado = os.environ.get("ADMIN_TOKEN", "")
    if not esperado or not x_admin_token or not secrets.compare_digest(x_admin_token, esperado):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Token de administrador inválido")


def obter_historico(request: Request) -> GerenciadorHistorico:
    return request.app.state.historico


@router.get(
    "/historico",
    response_model=List[EntregaResponse],
    dependencies=[Depends(exigir_admin)],
    summary="Histórico de tentativas de entrega, mais recentes primeiro",
)
def historico(
    canal: Optional[str] = None,
    status_entrega: Optional[StatusTentativa] = Query(default=None, alias="status"),
    limite: int = Query(default=50, ge=1, le=500),
    gerenciador: GerenciadorHistorico = Depends(obter_historico),
) -> List[EntregaResponse]:
    tentativas = gerenciador.consultar(canal=canal, status=status_entrega, limite=limite)
    return [EntregaResponse.de_tentativa(t) for t in tentativas]


@router.get(
    "/estatisticas",
    response_model=EstatisticasResponse,
    dependencies=[Depends(exigir_admin)],
    summary="Estatísticas de uso e latência",
)
def estatisticas(gerenciador: GerenciadorHistorico = Depends(obter_historico)) -> EstatisticasResponse:
    est = gerenciador.estatisticas()
    return EstatisticasResponse(
        total=est.total(),
        taxa_sucesso=round(est.taxa_sucesso(), 4),
        latencia_media_ms=round(est.latencia_media(), 1),
        latencia_maxima_ms=round(est.latencia_maxima(), 1),
        canal_mais_usado=est.canal_mais_usado(),
        total_por_canal=est.total_por_canal(),
    )
