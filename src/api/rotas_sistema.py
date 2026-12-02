"""Rotas de sistema: saúde e versão em execução (A1).

`/versao` devolve o commit em produção (o Render define RENDER_GIT_COMMIT),
o que permite provar na demonstração que o deploy aconteceu.
"""

from __future__ import annotations

import os

from fastapi import APIRouter
from pydantic import BaseModel

VERSAO_APP = "0.1.0"

router = APIRouter(tags=["sistema"])


class SaudeResponse(BaseModel):
    status: str


class VersaoResponse(BaseModel):
    versao: str
    commit: str


@router.get("/health", response_model=SaudeResponse, summary="Verifica se o serviço está no ar")
def health() -> SaudeResponse:
    return SaudeResponse(status="ok")


@router.get("/versao", response_model=VersaoResponse, summary="Versão e commit em execução")
def versao() -> VersaoResponse:
    commit = os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_SHA") or "local"
    return VersaoResponse(versao=VERSAO_APP, commit=commit)
