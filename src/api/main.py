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

from src.api import rotas_admin, rotas_api_keys, rotas_aplicacoes, rotas_auth, rotas_notificacoes, rotas_sistema
from src.api.rotas_notificacoes import NotificacaoRequest, NotificacaoResponse
from src.application.administradores import garantir_primeiro_administrador
from src.application.autenticador import AutenticadorDeChaves
from src.application.caso_uso import EnviarNotificacao
from src.application.limitador import LimitadorDeRequisicoes
from src.application.gerenciador_historico import GerenciadorHistorico
from src.application.gestao_api_keys import GestaoApiKeys
from src.application.gestao_aplicacoes import GestaoAplicacoes
from src.application.login import LimitadorTentativasLogin, ServicoLogin
from src.application.sessoes import GerenciadorSessoes, carregar_segredo
from src.adapters.discord_adapter import DiscordAdapter
from src.adapters.email_adapter import ConfigSmtp, EmailAdapter
from src.infrastructure.banco import criar_engine
from src.infrastructure.repositorio_administradores import (
    RepositorioAdministradores,
    RepositorioAdministradoresEmMemoria,
)
from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoesEmMemoria
from src.infrastructure.repositorio_tentativas import RepositorioTentativas
from src.infrastructure.repositorio_tentativas_sql import RepositorioTentativasSql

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


def _montar_cadastros(app: FastAPI, autenticador: Optional[AutenticadorDeChaves]) -> None:
    """Aplicações, API Keys e a autenticação do envio (#69, #72, #73).

    Os repositórios ficam em `app.state` para que o cadastro, a geração de
    chaves e a autenticação do envio leiam as mesmas instâncias: uma chave
    gerada no painel autentica o POST /notificacoes. Em memória até existir
    a versão em banco.
    """
    app.state.aplicacoes = RepositorioAplicacoesEmMemoria()
    app.state.api_keys = RepositorioApiKeysEmMemoria()
    app.state.gestao_aplicacoes = GestaoAplicacoes(app.state.aplicacoes, app.state.api_keys)
    app.state.gestao_api_keys = GestaoApiKeys(app.state.api_keys, app.state.aplicacoes)
    app.state.autenticador = autenticador or AutenticadorDeChaves(
        chaves=app.state.api_keys, aplicacoes=app.state.aplicacoes, limitador=LimitadorDeRequisicoes()
    )
    for rotas in (rotas_aplicacoes, rotas_api_keys):
        app.include_router(rotas.router)


def criar_app(
    caso_uso: Optional[EnviarNotificacao] = None,
    repositorio: Optional[RepositorioTentativas] = None,
    administradores: Optional[RepositorioAdministradores] = None,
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

    repositorio = repositorio if repositorio is not None else _criar_repositorio_padrao()
    app.state.caso_uso = caso_uso or _criar_caso_uso_padrao(repositorio)
    app.state.historico = GerenciadorHistorico(repositorio)
    _montar_autenticacao(app, administradores)
    _montar_cadastros(app, autenticador)
    for rotas in (rotas_sistema, rotas_admin, rotas_notificacoes):
        app.include_router(rotas.router)
    app.mount("/painel", StaticFiles(directory=DIRETORIO_PAINEL, html=True), name="painel")
    return app


app = criar_app()
