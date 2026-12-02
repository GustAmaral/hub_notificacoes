"""Rotas administrativas de consulta: histórico e estatísticas (RF13, RF14).

ESQUELETO (A1): devolvem dados fixos de exemplo para que o front-end possa
ser integrado. A tarefa A4 troca os dados fixos por dados reais do repositório,
mantendo exatamente o contrato publicado em docs/API.md.
"""

from __future__ import annotations

import os
import secrets
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel

router = APIRouter(tags=["administração"])


class EntregaResponse(BaseModel):
    id: str
    canal: str
    destino_mascarado: str
    status: str
    latencia_ms: float
    erro: Optional[str]
    timestamp: str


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


_HISTORICO_EXEMPLO = [
    EntregaResponse(id="a1", canal="discord", destino_mascarado="discord.com/…/a1b2", status="entregue",
                    latencia_ms=182.4, erro=None, timestamp="2026-12-07T14:02:11+00:00"),
    EntregaResponse(id="a2", canal="email", destino_mascarado="c***@exemplo.com", status="falhou",
                    latencia_ms=5012.0, erro="SMTP timeout", timestamp="2026-12-07T13:58:02+00:00"),
    EntregaResponse(id="a3", canal="discord", destino_mascarado="discord.com/…/a1b2", status="entregue",
                    latencia_ms=240.9, erro=None, timestamp="2026-12-07T13:40:45+00:00"),
    EntregaResponse(id="a4", canal="email", destino_mascarado="m***@exemplo.com", status="entregue",
                    latencia_ms=910.3, erro=None, timestamp="2026-12-07T12:15:30+00:00"),
]


@router.get(
    "/historico",
    response_model=List[EntregaResponse],
    dependencies=[Depends(exigir_admin)],
    summary="Histórico de tentativas de entrega (dados de exemplo no esqueleto)",
)
def historico(
    canal: Optional[str] = None,
    status_entrega: Optional[str] = Query(default=None, alias="status"),
    limite: int = Query(default=50, ge=1, le=500),
) -> List[EntregaResponse]:
    itens = [e for e in _HISTORICO_EXEMPLO if canal in (None, e.canal) and status_entrega in (None, e.status)]
    return itens[:limite]


@router.get(
    "/estatisticas",
    response_model=EstatisticasResponse,
    dependencies=[Depends(exigir_admin)],
    summary="Estatísticas de uso e latência (dados de exemplo no esqueleto)",
)
def estatisticas() -> EstatisticasResponse:
    return EstatisticasResponse(
        total=4,
        taxa_sucesso=0.75,
        latencia_media_ms=1086.4,
        latencia_maxima_ms=5012.0,
        canal_mais_usado="discord",
        total_por_canal={"discord": 2, "email": 2},
    )
