"""Sessões do painel com token assinado (épico 2, #66).

O token vai num cookie HttpOnly e tem o formato `<dados>.<assinatura>`: os
dados (id da sessão, administrador, e-mail e expiração) em JSON base64url e
a assinatura HMAC-SHA256 com a SECRET_KEY. Ninguém consegue forjar nem
estender uma sessão sem a chave. O logout revoga o id da sessão até ela
expirar.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Callable, Dict, Mapping, Optional, Tuple

from src.domain.administrador import Administrador

logger = logging.getLogger(__name__)

DURACAO_PADRAO_SEGUNDOS = 8 * 60 * 60
Relogio = Callable[[], float]


@dataclass(frozen=True)
class SessaoAdmin:
    """Quem está logado e até quando."""

    id_sessao: str
    administrador_id: str
    email: str
    expira_em: float


def carregar_segredo(ambiente: Optional[Mapping[str, str]] = None) -> bytes:
    """SECRET_KEY do ambiente; sem ela, uma chave aleatória por processo.

    A chave aleatória é segura, mas derruba as sessões a cada reinício.
    """
    ambiente = os.environ if ambiente is None else ambiente
    segredo = ambiente.get("SECRET_KEY", "").strip()
    if not segredo:
        logger.warning("SECRET_KEY não definida: as sessões do painel não sobrevivem a reinícios")
        return secrets.token_bytes(32)
    return segredo.encode("utf-8")


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).decode("ascii").rstrip("=")


def _de_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class GerenciadorSessoes:
    """Cria, valida e encerra sessões assinadas."""

    def __init__(
        self,
        segredo: bytes,
        duracao_segundos: int = DURACAO_PADRAO_SEGUNDOS,
        relogio: Relogio = time.time,
    ) -> None:
        self._segredo = segredo
        self.duracao_segundos = duracao_segundos
        self._relogio = relogio
        self._revogadas: Dict[str, float] = {}
        self._trava = threading.Lock()

    def criar(self, administrador: Administrador) -> Tuple[str, SessaoAdmin]:
        sessao = SessaoAdmin(
            id_sessao=secrets.token_urlsafe(16),
            administrador_id=administrador.id,
            email=administrador.email,
            expira_em=self._relogio() + self.duracao_segundos,
        )
        dados = _b64(json.dumps({
            "sid": sessao.id_sessao, "sub": sessao.administrador_id,
            "email": sessao.email, "exp": sessao.expira_em,
        }).encode("utf-8"))
        return f"{dados}.{self._assinar(dados)}", sessao

    def validar(self, token: Optional[str]) -> Optional[SessaoAdmin]:
        """A sessão do token, ou None se faltar, for forjada, expirada ou encerrada."""
        sessao = self._ler(token)
        if sessao is None or sessao.expira_em <= self._relogio():
            return None
        with self._trava:
            if sessao.id_sessao in self._revogadas:
                return None
        return sessao

    def encerrar(self, token: Optional[str]) -> None:
        sessao = self._ler(token)
        if sessao is None:
            return
        agora = self._relogio()
        with self._trava:
            self._revogadas = {sid: exp for sid, exp in self._revogadas.items() if exp > agora}
            self._revogadas[sessao.id_sessao] = sessao.expira_em

    def _assinar(self, dados: str) -> str:
        return _b64(hmac.new(self._segredo, dados.encode("ascii"), hashlib.sha256).digest())

    def _ler(self, token: Optional[str]) -> Optional[SessaoAdmin]:
        try:
            dados, assinatura = (token or "").split(".")
            if not hmac.compare_digest(assinatura, self._assinar(dados)):
                return None
            conteudo = json.loads(_de_b64(dados))
            return SessaoAdmin(conteudo["sid"], conteudo["sub"], conteudo["email"], float(conteudo["exp"]))
        except (ValueError, KeyError, TypeError, UnicodeError):
            return None
