"""API Key de uma aplicação cliente (épico 3, #71).

A chave em claro (`hub_live_...`) só existe no momento em que é gerada e é
mostrada uma única vez. O Hub guarda apenas o prefixo, para exibição, e o
SHA-256 da chave, para autenticar (RNF03). Como a chave tem 256 bits
aleatórios, um hash rápido basta; um hash lento (como o das senhas) só
deixaria cada requisição mais cara. Revogar é definitivo (RN06).
"""

from __future__ import annotations

import dataclasses
import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import FrozenSet, Iterable, Optional
from uuid import uuid4

from src.domain.excecoes import HubNotificacoesErro
from src.domain.value_objects import Canal

PREFIXO = "hub_live_"
CARACTERES_VISIVEIS = 8  # depois do prefixo, para reconhecer a chave na lista
LIMITE_PADRAO_POR_MINUTO = 60


class ChaveRevogadaErro(HubNotificacoesErro):
    """Tentativa de alterar ou reativar uma chave já revogada (RN06)."""


def hash_da_chave(chave_em_claro: str) -> str:
    """SHA-256 (hex) da chave em claro: é o que o Hub guarda e procura."""
    return hashlib.sha256((chave_em_claro or "").encode("utf-8")).hexdigest()


def _agora() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class PoliticaDaChave:
    """O que a chave pode fazer: canais, limite por minuto e validade."""

    canais: FrozenSet[str]
    limite_por_minuto: int = LIMITE_PADRAO_POR_MINUTO
    expira_em: Optional[datetime] = None

    @classmethod
    def criar(
        cls, canais: Iterable[str], limite_por_minuto: int = LIMITE_PADRAO_POR_MINUTO,
        expira_em: Optional[datetime] = None,
    ) -> "PoliticaDaChave":
        normalizados = frozenset(Canal(canal).valor for canal in canais)  # ValueError se não suportado
        if not normalizados:
            raise ValueError("A chave precisa liberar pelo menos um canal")
        if isinstance(limite_por_minuto, bool) or not isinstance(limite_por_minuto, int) or limite_por_minuto < 1:
            raise ValueError("O limite por minuto deve ser um inteiro maior que zero")
        if expira_em is not None and expira_em.tzinfo is None:
            raise ValueError("A expiração precisa de fuso horário")
        return cls(normalizados, limite_por_minuto, expira_em)


@dataclass(frozen=True)
class ChaveGerada:
    """Resultado da geração: a entidade a gravar e a chave em claro, a mostrar uma única vez."""

    api_key: "ApiKey"
    chave_em_claro: str = field(repr=False)


@dataclass(frozen=True)
class ApiKey:
    """Chave de uma aplicação. Nunca guarda a chave em claro."""

    id: str
    aplicacao_id: str
    prefixo: str
    hash: str = field(repr=False)
    politica: PoliticaDaChave
    criada_em: datetime
    ultimo_uso: Optional[datetime] = None
    revogada_em: Optional[datetime] = None

    @classmethod
    def gerar(cls, aplicacao_id: str, politica: PoliticaDaChave, agora: Optional[datetime] = None) -> ChaveGerada:
        if not (aplicacao_id or "").strip():
            raise ValueError("A chave precisa pertencer a uma aplicação")
        chave = PREFIXO + secrets.token_urlsafe(32)
        api_key = cls(
            id=str(uuid4()),
            aplicacao_id=aplicacao_id,
            prefixo=chave[: len(PREFIXO) + CARACTERES_VISIVEIS],
            hash=hash_da_chave(chave),
            politica=politica,
            criada_em=agora or _agora(),
        )
        return ChaveGerada(api_key, chave)

    # --- consultas ---

    def confere(self, chave_em_claro: str) -> bool:
        return hmac.compare_digest(hash_da_chave(chave_em_claro), self.hash)

    @property
    def revogada(self) -> bool:
        return self.revogada_em is not None

    def expirada(self, agora: Optional[datetime] = None) -> bool:
        expira_em = self.politica.expira_em
        return expira_em is not None and (agora or _agora()) >= expira_em

    def status(self, agora: Optional[datetime] = None) -> str:
        """`revogada`, `expirada` ou `ativa` (nessa prioridade)."""
        if self.revogada:
            return "revogada"
        return "expirada" if self.expirada(agora) else "ativa"

    def pode_autenticar(self, agora: Optional[datetime] = None) -> bool:
        """Não revogada e dentro da validade. A aplicação ativa é conferida à parte (#73)."""
        return self.status(agora) == "ativa"

    def permite_canal(self, canal: str) -> bool:
        return (canal or "").strip().lower() in self.politica.canais

    # --- mudanças (devolvem cópias) ---

    def registrar_uso(self, agora: Optional[datetime] = None) -> "ApiKey":
        if self.revogada:
            raise ChaveRevogadaErro("Chave revogada não pode ser usada")
        return dataclasses.replace(self, ultimo_uso=agora or _agora())

    def revogar(self, agora: Optional[datetime] = None) -> "ApiKey":
        """Revoga para sempre; revogar de novo mantém a data da primeira revogação."""
        if self.revogada:
            return self
        return dataclasses.replace(self, revogada_em=agora or _agora())
