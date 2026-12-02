"""Dependência que exige a sessão do administrador (épico 2, #66).

As rotas do painel usam `Depends(exigir_sessao)`: sem o cookie de sessão,
com um cookie forjado, expirado ou encerrado, a resposta é 401.
"""

from __future__ import annotations

from fastapi import HTTPException, Request, status

from src.application.sessoes import SessaoAdmin

NOME_COOKIE = "hub_sessao"


def exigir_sessao(request: Request) -> SessaoAdmin:
    sessao = request.app.state.sessoes.validar(request.cookies.get(NOME_COOKIE))
    if sessao is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Sessão ausente ou expirada")
    return sessao
