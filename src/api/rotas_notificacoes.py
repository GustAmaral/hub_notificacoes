"""Rota de envio de notificações: POST /notificacoes (RF01, RNF01).

Traduz a requisição HTTP em um DTO de entrada, pede o aceite ao caso de
uso e agenda a entrega para depois do 202. Erros de domínio viram a
resposta HTTP correspondente. O caso de uso vem de `app.state.caso_uso`,
definido em `criar_app`, o que permite injetar dublês nos testes.
"""

from __future__ import annotations

from typing import Dict, Optional, Type

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel

from src.api.autenticacao import exigir_api_key
from src.application.autenticador import LimiteExcedidoErro
from src.application.dto import EntradaNotificacao
from src.domain.excecoes import (
    CanalNaoPermitidoErro,
    CanalNaoSuportadoErro,
    ChaveInvalidaErro,
    HubNotificacoesErro,
    PayloadIncompletoErro,
)

router = APIRouter(tags=["notificações"])

# Erros de domínio que viram resposta HTTP; subclasses (ex.: DestinoInvalidoErro) herdam o status.
STATUS_POR_ERRO: Dict[Type[HubNotificacoesErro], int] = {
    ChaveInvalidaErro: status.HTTP_401_UNAUTHORIZED,
    CanalNaoPermitidoErro: status.HTTP_403_FORBIDDEN,  # RN02, decisão D2
    LimiteExcedidoErro: status.HTTP_429_TOO_MANY_REQUESTS,
    PayloadIncompletoErro: 422,  # a constante mudou de nome entre versões do Starlette
    CanalNaoSuportadoErro: status.HTTP_400_BAD_REQUEST,
}


class NotificacaoRequest(BaseModel):
    """Payload de entrada da requisição HTTP (a API Key vai no header X-API-Key)."""

    canal: str
    destino: Optional[str] = None
    conteudo: str
    tipo: str


class NotificacaoResponse(BaseModel):
    """Resposta HTTP da API."""

    status: str
    mensagem: str
    notificacao_id: str


def status_do_erro(erro: Exception) -> Optional[int]:
    """Status HTTP de um erro de domínio conhecido, ou None para os demais (que viram 500)."""
    return next((codigo for tipo, codigo in STATUS_POR_ERRO.items() if isinstance(erro, tipo)), None)


def erro_http(erro: HubNotificacoesErro) -> HTTPException:
    """HTTPException do erro de domínio; o 429 leva o header Retry-After."""
    cabecalhos = {"Retry-After": str(erro.retry_after)} if isinstance(erro, LimiteExcedidoErro) else None
    return HTTPException(status_do_erro(erro), detail=str(erro), headers=cabecalhos)


def _autenticar_e_aceitar(estado, api_key: str, corpo: NotificacaoRequest):
    """Confere a chave (401/403/429) e pede o aceite ao caso de uso."""
    chave = estado.autenticador.autenticar(api_key, corpo.canal)
    entrada = EntradaNotificacao(  # a notificação guarda só o prefixo da chave (RNF03)
        api_key=chave.prefixo, canal=corpo.canal, destino=corpo.destino or "",
        conteudo=corpo.conteudo, tipo=corpo.tipo,
    )
    return estado.caso_uso.aceitar(entrada)


@router.post(
    "/notificacoes",
    response_model=NotificacaoResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Envia uma notificação para um canal de destino",
)
async def enviar_notificacao(
    corpo: NotificacaoRequest,
    request: Request,
    tarefas: BackgroundTasks,
    api_key: str = Depends(exigir_api_key),
) -> NotificacaoResponse:
    caso_uso = request.app.state.caso_uso
    try:
        notificacao = _autenticar_e_aceitar(request.app.state, api_key, corpo)
    except tuple(STATUS_POR_ERRO) as exc:
        raise erro_http(exc) from exc

    # A entrega (chamada ao provedor) roda depois que o 202 sai (RNF01).
    tarefas.add_task(caso_uso.entregar, notificacao)
    return NotificacaoResponse(
        status="aceito",
        mensagem="Notificação recebida e encaminhada para envio",
        notificacao_id=notificacao.id,
    )
