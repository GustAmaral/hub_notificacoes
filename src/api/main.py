"""Camada de entrada da API (FastAPI).

Monta a aplicação: cria o caso de uso, registra os roteadores e serve o
painel. As rotas ficam em módulos próprios (`rotas_notificacoes`,
`rotas_sistema`, `rotas_admin`); este arquivo não contém regras de
negócio (evita Feature Envy e God Class).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api import rotas_admin, rotas_notificacoes, rotas_sistema
from src.api.rotas_notificacoes import NotificacaoRequest, NotificacaoResponse
from src.application.caso_uso import EnviarNotificacao
from src.adapters.discord_adapter import DiscordAdapter
from src.adapters.email_adapter import EmailAdapter
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria


DIRETORIO_PAINEL = Path(__file__).resolve().parent.parent / "web" / "static"

__all__ = ["app", "criar_app", "NotificacaoRequest", "NotificacaoResponse"]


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
    app.state.caso_uso = caso_uso or _criar_caso_uso_padrao()
    app.include_router(rotas_sistema.router)
    app.include_router(rotas_admin.router)
    app.include_router(rotas_notificacoes.router)
    app.mount("/painel", StaticFiles(directory=DIRETORIO_PAINEL, html=True), name="painel")
    return app


app = criar_app()
