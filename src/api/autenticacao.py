"""Header X-API-Key das aplicações cliente (RF01, RF02, RNF03).

Aqui só se exige que o header exista. Conferir a chave (hash, status,
aplicação ativa, canal permitido e limite) é papel do AutenticadorDeChaves
(#73), sobre as API Keys persistidas; nenhuma chave fica no código nem em
variável de ambiente.
"""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

_esquema_api_key = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API Key da aplicação cliente (hub_live_...), gerada no painel",
)


def exigir_api_key(api_key: Optional[str] = Security(_esquema_api_key)) -> str:
    """Devolve a chave enviada no header ou responde 401 se ela faltar."""
    if not api_key or not api_key.strip():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Header X-API-Key ausente")
    return api_key.strip()
