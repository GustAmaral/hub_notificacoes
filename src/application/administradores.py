"""Criação do primeiro administrador na subida (épico 2, #65).

Lê ADMIN_EMAIL e ADMIN_PASSWORD e cria o administrador só se ainda não
houver nenhum. Configuração ausente ou inválida não derruba a API: só
avisa no log que ninguém conseguirá entrar no painel.
"""

from __future__ import annotations

import logging
import os
from typing import Mapping, Optional

from src.domain.administrador import Administrador
from src.infrastructure.repositorio_administradores import RepositorioAdministradores

logger = logging.getLogger(__name__)


def garantir_primeiro_administrador(
    repositorio: RepositorioAdministradores, ambiente: Optional[Mapping[str, str]] = None
) -> Optional[Administrador]:
    """Cria o administrador de ADMIN_EMAIL/ADMIN_PASSWORD se não houver nenhum; devolve-o ou None."""
    if repositorio.contar() > 0:
        return None
    ambiente = os.environ if ambiente is None else ambiente
    email = ambiente.get("ADMIN_EMAIL", "").strip()
    senha = ambiente.get("ADMIN_PASSWORD", "")
    if not email or not senha:
        logger.warning("Nenhum administrador cadastrado: defina ADMIN_EMAIL e ADMIN_PASSWORD para criar o primeiro")
        return None
    try:
        administrador = Administrador.novo(email, senha)
    except ValueError as exc:
        # A mensagem nunca contém a senha (só o motivo, ou o e-mail inválido).
        logger.warning("ADMIN_EMAIL/ADMIN_PASSWORD inválidos, administrador não criado: %s", exc)
        return None
    repositorio.salvar(administrador)
    logger.info("Primeiro administrador criado a partir de ADMIN_EMAIL")
    return administrador
