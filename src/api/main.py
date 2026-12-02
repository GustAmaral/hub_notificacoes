"""Camada de entrada da API (FastAPI).

Expoe o endpoint POST /notificacoes. A camada de API tem uma única
responsabilidade: traduzir a requisição HTTP em um DTO de entrada,
chamar o caso de uso e traduzir o resultado de volta em uma resposta
HTTP. Não contém regras de negócio (evita Feature Envy e God Class).
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.api import rotas_admin, rotas_sistema
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.domain.excecoes import (
    ChaveInvalidaErro,
    PayloadIncompletoErro,
    CanalNaoSuportadoErro,
)
from src.adapters.discord_adapter import DiscordAdapter
from src.adapters.email_adapter import EmailAdapter
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria


DIRETORIO_PAINEL = Path(__file__).resolve().parent.parent / "web" / "static"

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


def _criar_caso_uso_padrao() -> EnviarNotificacao:
    """Caso de uso com dependências padrão (produção)."""
    return EnviarNotificacao(
        repositorio=RepositorioTentativasEmMemoria(),
        adaptadores={
            "discord": DiscordAdapter(),
            "email": EmailAdapter(),
        },
        chaves_validas={"chave-valida-exemplo"},
    )


def criar_app(caso_uso: Optional[EnviarNotificacao] = None) -> FastAPI:
    """Cria a aplicação FastAPI com o caso de uso injetado.

    Permite injetar um caso de uso diferente (ex.: com adaptadores
    falsos) nos testes unitários, sem acoplar a API a uma implementação
    concreta.
    """
    app = FastAPI(
        title="Hub Unificado de Notificações",
        description="API/Middleware de envio de notificações para múltiplos canais",
        version="0.1.0",
    )

    caso_uso = caso_uso or _criar_caso_uso_padrao()
    app.include_router(rotas_sistema.router)
    app.include_router(rotas_admin.router)

    @app.post(
        "/notificacoes",
        response_model=NotificacaoResponse,
        status_code=status.HTTP_202_ACCEPTED,
        summary="Envia uma notificação para um canal de destino",
    )
    async def enviar_notificacao(request: NotificacaoRequest) -> NotificacaoResponse:
        entrada = EntradaNotificacao(**request.model_dump())
        try:
            saida = caso_uso.executar(entrada)
        except tuple(STATUS_POR_ERRO) as exc:
            raise HTTPException(STATUS_POR_ERRO[type(exc)], detail=str(exc)) from exc
        return NotificacaoResponse(**asdict(saida))

    app.mount("/painel", StaticFiles(directory=DIRETORIO_PAINEL, html=True), name="painel")
    return app


app = criar_app()
