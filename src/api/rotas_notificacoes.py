"""Rota de envio de notificações (RF01).

Traduz a requisição HTTP em um DTO de entrada, chama o caso de uso e
traduz o resultado (ou o erro de domínio) de volta em resposta HTTP.
O caso de uso vem de `app.state.caso_uso`, definido em `criar_app`, o que
permite injetar dublês nos testes.
"""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from src.application.dto import EntradaNotificacao
from src.domain.excecoes import (
    CanalNaoSuportadoErro,
    ChaveInvalidaErro,
    PayloadIncompletoErro,
)

router = APIRouter(tags=["notificações"])

# Erros de domínio que viram resposta HTTP (os demais sobem como 500).
STATUS_POR_ERRO = {
    ChaveInvalidaErro: 401,
    PayloadIncompletoErro: 422,
    CanalNaoSuportadoErro: 400,
}


class NotificacaoRequest(BaseModel):
    """Payload de entrada da requisição HTTP."""

    api_key: str
    canal: str
    destino: str
    conteudo: str
    tipo: str


class NotificacaoResponse(BaseModel):
    """Resposta HTTP da API."""

    status: str
    mensagem: str
    notificacao_id: str


@router.post(
    "/notificacoes",
    response_model=NotificacaoResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Envia uma notificação para um canal de destino",
)
async def enviar_notificacao(corpo: NotificacaoRequest, request: Request) -> NotificacaoResponse:
    entrada = EntradaNotificacao(**corpo.model_dump())
    try:
        saida = request.app.state.caso_uso.executar(entrada)
    except tuple(STATUS_POR_ERRO) as exc:
        raise HTTPException(STATUS_POR_ERRO[type(exc)], detail=str(exc)) from exc
    return NotificacaoResponse(**asdict(saida))
