"""Administrador do painel e hash de senha (épico 2, #65).

A senha nunca é guardada nem exibida em texto puro (RNF03): vira um hash
scrypt com sal aleatório, e a conferência é feita em tempo constante.
Os parâmetros do scrypt ficam gravados junto com o hash, então dá para
endurecê-los no futuro sem invalidar as senhas já cadastradas.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from typing import Optional
from uuid import uuid4

from src.domain.value_objects import Email

TAMANHO_MINIMO_SENHA = 8

_TAMANHO_SAL = 16
_MEMORIA_MAXIMA = 64 * 1024 * 1024


@dataclass(frozen=True)
class ParametrosScrypt:
    """Custo do scrypt (RFC 7914) e tamanho do hash gerado."""

    n: int = 2**14  # com r=8: ~16 MiB de memória e algumas dezenas de ms por hash
    r: int = 8
    p: int = 1
    tamanho: int = 32


PARAMETROS_PADRAO = ParametrosScrypt()


def _scrypt(senha: str, sal: bytes, parametros: ParametrosScrypt) -> bytes:
    return hashlib.scrypt(
        senha.encode("utf-8"), salt=sal, n=parametros.n, r=parametros.r, p=parametros.p,
        dklen=parametros.tamanho, maxmem=_MEMORIA_MAXIMA,
    )


def _b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode("ascii")


@dataclass(frozen=True)
class SenhaHash:
    """Hash de senha no formato `scrypt$n$r$p$sal$hash` (sal e hash em base64)."""

    valor: str = field(repr=False)

    @classmethod
    def gerar(cls, senha: str) -> "SenhaHash":
        """Gera o hash de uma senha nova, com sal aleatório."""
        if not senha or len(senha) < TAMANHO_MINIMO_SENHA:
            raise ValueError(f"A senha precisa ter pelo menos {TAMANHO_MINIMO_SENHA} caracteres")
        sal, par = secrets.token_bytes(_TAMANHO_SAL), PARAMETROS_PADRAO
        derivada = _scrypt(senha, sal, par)
        return cls(f"scrypt${par.n}${par.r}${par.p}${_b64(sal)}${_b64(derivada)}")

    def confere(self, senha: str) -> bool:
        """True se a senha bate com o hash; compara em tempo constante."""
        try:
            algoritmo, n, r, p, sal, esperado = self.valor.split("$")
            sal_bytes, esperado_bytes = base64.b64decode(sal), base64.b64decode(esperado)
            parametros = ParametrosScrypt(int(n), int(r), int(p), len(esperado_bytes))
            obtido = _scrypt(senha, sal_bytes, parametros)
        except (ValueError, TypeError):
            return False  # hash corrompido ou em outro formato nunca autentica
        return algoritmo == "scrypt" and hmac.compare_digest(obtido, esperado_bytes)


@lru_cache(maxsize=1)
def _hash_ficticio() -> SenhaHash:
    return SenhaHash.gerar(secrets.token_urlsafe(16))


@dataclass(frozen=True)
class Administrador:
    """Pessoa que entra no painel. O e-mail é único e normalizado em minúsculas."""

    id: str
    email: str
    senha_hash: SenhaHash = field(repr=False)
    criado_em: str

    @classmethod
    def novo(cls, email: str, senha: str) -> "Administrador":
        return cls(
            id=str(uuid4()),
            email=Email((email or "").strip()).valor,
            senha_hash=SenhaHash.gerar(senha),
            criado_em=datetime.now(timezone.utc).isoformat(),
        )

    def confere_senha(self, senha: str) -> bool:
        return self.senha_hash.confere(senha)


def credenciais_conferem(administrador: Optional[Administrador], senha: str) -> bool:
    """Confere a senha gastando o mesmo tempo quando o e-mail não existe.

    Sem isso, um login com e-mail desconhecido responderia mais rápido e
    revelaria quais e-mails são de administradores.
    """
    if administrador is None:
        _hash_ficticio().confere(senha)
        return False
    return administrador.confere_senha(senha)
