"""Objetos de transferência de dados (DTOs) da camada de aplicação.

Agrupam os dados de entrada e saída do caso de uso para evitar métodos
com muitos parâmetros (code smell Long Parameter List).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class EntradaNotificacao:
    """Dados recebidos da aplicação cliente via endpoint HTTP."""

    api_key: str
    canal: str
    destino: str
    conteudo: str
    tipo: str
    aplicacao_id: Optional[str] = None  # da API Key autenticada (#77)


@dataclass(frozen=True)
class SaidaNotificacao:
    """Resposta retornada à aplicação cliente."""

    status: str
    mensagem: str
    notificacao_id: str


@dataclass(frozen=True)
class ResultadoEnvio:
    """Resultado de uma chamada ao provedor: se entregou, quanto demorou e o motivo da falha."""

    entregue: bool
    latencia_ms: float
    erro: str | None = None
