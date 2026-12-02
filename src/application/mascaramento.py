"""Mascaramento do destino de uma entrega (RNF03).

A URL de um webhook do Discord é uma credencial: quem a conhece consegue
postar no canal. Um e-mail é dado pessoal. As consultas de histórico só
mostram uma versão mascarada, suficiente para reconhecer o destino.
"""

from __future__ import annotations

from urllib.parse import urlsplit

SUFIXO_VISIVEL = 4


def mascarar_destino(destino: str) -> str:
    """Devolve o destino sem a parte sensível.

    - URL: host e os 4 últimos caracteres (`discord.com/…/a1b2`).
    - E-mail: primeira letra e domínio (`c***@exemplo.com`).
    - Outros: só os 4 últimos caracteres (`…a1b2`), ou `***` se for curto.
    """
    destino = (destino or "").strip()
    if "://" in destino:
        return _mascarar_url(destino)
    if "@" in destino:
        return _mascarar_email(destino)
    return _mascarar_texto(destino)


def _mascarar_url(url: str) -> str:
    partes = urlsplit(url)
    caminho = partes.path.rstrip("/")
    return f"{partes.hostname or ''}/…/{caminho[-SUFIXO_VISIVEL:]}"


def _mascarar_email(email: str) -> str:
    local, _, dominio = email.rpartition("@")
    return f"{local[:1]}***@{dominio}"


def _mascarar_texto(texto: str) -> str:
    if len(texto) <= 2 * SUFIXO_VISIVEL:
        return "***"
    return f"…{texto[-SUFIXO_VISIVEL:]}"
