"""Camada de entrada da API (FastAPI): monta a aplicação.

Cria o caso de uso com as dependências de produção, registra os
roteadores e serve o painel. As rotas ficam em módulos próprios
(`rotas_notificacoes`, `rotas_admin`, `rotas_sistema`); este arquivo não
contém regras de negócio (evita Feature Envy e God Class).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from src.api import rotas_admin, rotas_notificacoes, rotas_sistema
from src.api.rotas_notificacoes import NotificacaoRequest, NotificacaoResponse
from src.application.autenticador import AutenticadorDeChaves
from src.application.caso_uso import EnviarNotificacao
from src.application.limitador import LimitadorDeRequisicoes
from src.application.gerenciador_historico import GerenciadorHistorico
from src.adapters.discord_adapter import DiscordAdapter
from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria
from src.adapters.email_adapter import ConfigSmtp, EmailAdapter
from src.infrastructure.repositorio_tentativas import (
    RepositorioTentativas,
    RepositorioTentativasEmMemoria,
)

__all__ = ["app", "criar_app", "NotificacaoRequest", "NotificacaoResponse"]


DIRETORIO_PAINEL = Path(__file__).resolve().parent.parent / "web" / "static"


def _criar_caso_uso_padrao(repositorio: RepositorioTentativas) -> EnviarNotificacao:
    """Caso de uso com dependências padrão (produção)."""
    return EnviarNotificacao(
        repositorio=repositorio,
        adaptadores={
            "discord": DiscordAdapter(webhook_padrao=os.environ.get("DISCORD_WEBHOOK_URL")),
            "email": EmailAdapter(config=ConfigSmtp.do_ambiente()),
        },
    )


def _criar_autenticador_padrao() -> AutenticadorDeChaves:
    """Autenticador sobre os repositórios de chaves e aplicações.

    Em memória até a persistência do #62; as chaves são geradas no painel (#72).
    """
    return AutenticadorDeChaves(
        chaves=RepositorioApiKeysEmMemoria(),
        aplicacoes=RepositorioAplicacoesEmMemoria(),
        limitador=LimitadorDeRequisicoes(),
    )


def criar_app(
    caso_uso: Optional[EnviarNotificacao] = None,
    repositorio: Optional[RepositorioTentativas] = None,
    autenticador: Optional[AutenticadorDeChaves] = None,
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

    repositorio = repositorio if repositorio is not None else RepositorioTentativasEmMemoria()
    app.state.caso_uso = caso_uso or _criar_caso_uso_padrao(repositorio)
    app.state.autenticador = autenticador or _criar_autenticador_padrao()
    app.state.historico = GerenciadorHistorico(repositorio)
    for rotas in (rotas_sistema, rotas_admin, rotas_notificacoes):
        app.include_router(rotas.router)
    app.mount("/painel", StaticFiles(directory=DIRETORIO_PAINEL, html=True), name="painel")
    return app


app = criar_app()
