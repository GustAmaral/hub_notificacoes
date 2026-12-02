"""Repositório de administradores (épico 2, #65).

Mesmo padrão do repositório de tentativas: um contrato e uma versão em
memória. A versão em banco (SQLAlchemy) segue o mesmo contrato e entra
junto com a persistência do #62.
"""

from __future__ import annotations

from typing import Dict, Optional

from src.domain.administrador import Administrador


class AdministradorJaExisteErro(ValueError):
    """Já existe um administrador com este e-mail."""


class RepositorioAdministradores:
    """Contrato do repositório de administradores."""

    def salvar(self, administrador: Administrador) -> None:  # pragma: no cover - contrato
        """Grava um administrador novo; e-mail repetido levanta AdministradorJaExisteErro."""
        raise NotImplementedError

    def buscar_por_email(self, email: str) -> Optional[Administrador]:  # pragma: no cover - contrato
        raise NotImplementedError

    def contar(self) -> int:  # pragma: no cover - contrato
        raise NotImplementedError


class RepositorioAdministradoresEmMemoria(RepositorioAdministradores):
    """Administradores guardados em memória, indexados pelo e-mail em minúsculas."""

    def __init__(self) -> None:
        self._por_email: Dict[str, Administrador] = {}

    def salvar(self, administrador: Administrador) -> None:
        chave = administrador.email.lower()
        if chave in self._por_email:
            raise AdministradorJaExisteErro("Já existe um administrador com este e-mail")
        self._por_email[chave] = administrador

    def buscar_por_email(self, email: str) -> Optional[Administrador]:
        return self._por_email.get((email or "").strip().lower())

    def contar(self) -> int:
        return len(self._por_email)
