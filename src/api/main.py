"""Camada de entrada da API (FastAPI).

Expoe o endpoint POST /notificacoes. A camada de API tem uma única
responsabilidade: traduzir a requisição HTTP em um DTO de entrada,
chamar o caso de uso e traduzir o resultado de volta em uma resposta
HTTP. Não contém regras de negócio (evita Feature Envy e God Class).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.api import rotas_admin, rotas_auth, rotas_sistema
from src.api.autenticacao import carregar_chaves_api, exigir_api_key
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.application.administradores import garantir_primeiro_administrador
from src.application.gerenciador_historico import GerenciadorHistorico
from src.application.login import LimitadorTentativasLogin, ServicoLogin
from src.application.sessoes import GerenciadorSessoes, carregar_segredo
from src.domain.excecoes import (
    ChaveInvalidaErro,
    PayloadIncompletoErro,
    CanalNaoSuportadoErro,
)
from src.adapters.discord_adapter import DiscordAdapter
from src.adapters.email_adapter import ConfigSmtp, EmailAdapter
from src.infrastructure.banco import criar_engine
from src.infrastructure.repositorio_administradores import (
    RepositorioAdministradores,
    RepositorioAdministradoresEmMemoria,
)
from src.infrastructure.repositorio_tentativas import RepositorioTentativas
from src.infrastructure.repositorio_tentativas_sql import RepositorioTentativasSql


DIRETORIO_PAINEL = Path(__file__).resolve().parent.parent / "web" / "static"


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


def _criar_caso_uso_padrao(repositorio: RepositorioTentativas) -> EnviarNotificacao:
    """Caso de uso com dependências padrão (produção)."""
    return EnviarNotificacao(
        repositorio=repositorio,
        adaptadores={
            "discord": DiscordAdapter(webhook_padrao=os.environ.get("DISCORD_WEBHOOK_URL")),
            "email": EmailAdapter(config=ConfigSmtp.do_ambiente()),
        },
        chaves_validas=carregar_chaves_api(),
    )


def _criar_repositorio_padrao() -> RepositorioTentativas:
    """Banco de `DATABASE_URL` (PostgreSQL no Render) ou o SQLite local `hub.db`."""
    return RepositorioTentativasSql(criar_engine(os.environ.get("DATABASE_URL")))


def _montar_autenticacao(app: FastAPI, administradores: Optional[RepositorioAdministradores]) -> None:
    """Administradores, sessões e login do painel (#65, #66)."""
    if administradores is None:
        administradores = RepositorioAdministradoresEmMemoria()
    garantir_primeiro_administrador(administradores)
    app.state.administradores = administradores
    app.state.sessoes = GerenciadorSessoes(carregar_segredo())
    app.state.login = ServicoLogin(administradores, app.state.sessoes, LimitadorTentativasLogin())
    app.include_router(rotas_auth.router)


def criar_app(
    caso_uso: Optional[EnviarNotificacao] = None,
    repositorio: Optional[RepositorioTentativas] = None,
    administradores: Optional[RepositorioAdministradores] = None,
) -> FastAPI:
    """Cria a aplicação FastAPI com o caso de uso injetado.

    Permite injetar um caso de uso diferente (ex.: com adaptadores
    falsos) nos testes unitários, sem acoplar a API a uma implementação
    concreta. O envio e as consultas de histórico usam o mesmo
    repositório; ao injetar `caso_uso`, passe também o repositório dele.
    """
    app = FastAPI(
        title="Hub Unificado de Notificações",
        description="API/Middleware de envio de notificações para múltiplos canais",
        version="0.1.0",
    )

    repositorio = repositorio if repositorio is not None else _criar_repositorio_padrao()
    caso_uso = caso_uso or _criar_caso_uso_padrao(repositorio)
    app.state.historico = GerenciadorHistorico(repositorio)
    _montar_autenticacao(app, administradores)
    app.include_router(rotas_sistema.router)
    app.include_router(rotas_admin.router)

    @app.post(
        "/notificacoes",
        response_model=NotificacaoResponse,
        status_code=status.HTTP_202_ACCEPTED,
        summary="Envia uma notificação para um canal de destino",
    )
    async def enviar_notificacao(
        request: NotificacaoRequest,
        tarefas: BackgroundTasks,
        api_key: str = Depends(exigir_api_key),
    ) -> NotificacaoResponse:
        entrada = EntradaNotificacao(
            api_key=api_key,
            canal=request.canal,
            destino=request.destino or "",
            conteudo=request.conteudo,
            tipo=request.tipo,
        )
        try:
            notificacao = caso_uso.aceitar(entrada)
        except ChaveInvalidaErro as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=str(exc),
            ) from exc
        except PayloadIncompletoErro as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except CanalNaoSuportadoErro as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        # A entrega (chamada ao provedor) roda depois que o 202 sai (RNF01).
        tarefas.add_task(caso_uso.entregar, notificacao)
        return NotificacaoResponse(
            status="aceito",
            mensagem="Notificação recebida e encaminhada para envio",
            notificacao_id=notificacao.id,
        )

    app.mount("/painel", StaticFiles(directory=DIRETORIO_PAINEL, html=True), name="painel")
    return app


app = criar_app()
