"""Autenticação de aplicações cliente por API Key (RF01, RF02, RNF03).

O cliente envia a chave no header `X-API-Key`. As chaves aceitas vêm da
variável de ambiente `HUB_API_KEYS` (separadas por vírgula), nunca do
código. Sem a variável configurada, nenhuma chave é aceita (falha fechada).
"""

from __future__ import annotations

import os
from typing import FrozenSet, Optional

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

VARIAVEL_CHAVES = "HUB_API_KEYS"

_esquema_api_key = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description=f"Chave da aplicação cliente, cadastrada em {VARIAVEL_CHAVES}",
)


def carregar_chaves_api() -> FrozenSet[str]:
    """Lê as chaves válidas de HUB_API_KEYS, ignorando espaços e itens vazios."""
    bruto = os.environ.get(VARIAVEL_CHAVES, "")
    return frozenset(chave.strip() for chave in bruto.split(",") if chave.strip())


def exigir_api_key(api_key: Optional[str] = Security(_esquema_api_key)) -> str:
    """Devolve a chave enviada no header ou responde 401 se ela faltar.

    Conferir se a chave é válida continua sendo papel do caso de uso (RN01).
    """
    if not api_key or not api_key.strip():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Header X-API-Key ausente")
    return api_key
