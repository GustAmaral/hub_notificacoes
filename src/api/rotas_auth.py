"""Rotas de login do painel: entrar, sair e quem está logado (épico 2, #66).

O token da sessão vai num cookie HttpOnly (o JavaScript não lê), Secure
(só HTTPS; navegadores aceitam em http://localhost) e SameSite=Strict
(não vai em requisições vindas de outros sites, o que barra CSRF).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel

from src.api.sessao import NOME_COOKIE, exigir_sessao
from src.application.sessoes import SessaoAdmin
from src.domain.excecoes import CredenciaisInvalidasErro, LoginBloqueadoErro

router = APIRouter(prefix="/auth", tags=["autenticação"])

ATRIBUTOS_COOKIE = {"path": "/", "httponly": True, "secure": True, "samesite": "strict"}


class LoginRequest(BaseModel):
    email: str
    senha: str


class AdministradorResponse(BaseModel):
    id: str
    email: str


def _resposta(sessao: SessaoAdmin) -> AdministradorResponse:
    return AdministradorResponse(id=sessao.administrador_id, email=sessao.email)


@router.post(
    "/login",
    response_model=AdministradorResponse,
    summary="Entra no painel e recebe o cookie de sessão",
    responses={401: {"description": "Credenciais inválidas"}, 429: {"description": "Login bloqueado por excesso de tentativas"}},
)
def entrar(corpo: LoginRequest, request: Request, response: Response) -> AdministradorResponse:
    try:
        token, sessao = request.app.state.login.entrar(corpo.email, corpo.senha)
    except LoginBloqueadoErro as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc),
                            headers={"Retry-After": str(exc.segundos)}) from exc
    except CredenciaisInvalidasErro as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    response.set_cookie(NOME_COOKIE, token, max_age=request.app.state.sessoes.duracao_segundos, **ATRIBUTOS_COOKIE)
    return _resposta(sessao)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Encerra a sessão")
def sair(request: Request) -> Response:
    request.app.state.sessoes.encerrar(request.cookies.get(NOME_COOKIE))
    resposta = Response(status_code=status.HTTP_204_NO_CONTENT)
    resposta.delete_cookie(NOME_COOKIE, **ATRIBUTOS_COOKIE)
    return resposta


@router.get(
    "/me",
    response_model=AdministradorResponse,
    summary="Administrador da sessão atual",
    responses={401: {"description": "Sessão ausente ou expirada"}},
)
def quem_sou(sessao: SessaoAdmin = Depends(exigir_sessao)) -> AdministradorResponse:
    return _resposta(sessao)
