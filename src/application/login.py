"""Login do administrador com bloqueio temporário (épico 2, #66).

Depois de 5 senhas erradas seguidas para o mesmo e-mail, o login fica
bloqueado por 5 minutos, inclusive com a senha certa. A mensagem de erro
é a mesma para e-mail desconhecido e senha errada, e o tempo gasto também
(`credenciais_conferem`), para não revelar quais e-mails existem.
"""

from __future__ import annotations

import math
import threading
import time
from typing import Dict, Tuple

from src.application.sessoes import GerenciadorSessoes, Relogio, SessaoAdmin
from src.domain.administrador import credenciais_conferem
from src.domain.excecoes import CredenciaisInvalidasErro, LoginBloqueadoErro
from src.infrastructure.repositorio_administradores import RepositorioAdministradores

MAXIMO_FALHAS = 5
BLOQUEIO_SEGUNDOS = 5 * 60


class LimitadorTentativasLogin:
    """Conta falhas seguidas por e-mail e bloqueia ao atingir o máximo."""

    def __init__(
        self,
        maximo_falhas: int = MAXIMO_FALHAS,
        bloqueio_segundos: int = BLOQUEIO_SEGUNDOS,
        relogio: Relogio = time.time,
    ) -> None:
        self._maximo = maximo_falhas
        self._bloqueio = bloqueio_segundos
        self._relogio = relogio
        self._falhas: Dict[str, int] = {}
        self._bloqueado_ate: Dict[str, float] = {}
        self._trava = threading.Lock()

    def segundos_restantes(self, chave: str) -> int:
        """Quanto falta para o desbloqueio (0 se não está bloqueado)."""
        with self._trava:
            restante = self._bloqueado_ate.get(chave, 0.0) - self._relogio()
            if restante <= 0:
                self._bloqueado_ate.pop(chave, None)
                return 0
            return math.ceil(restante)

    def registrar_falha(self, chave: str) -> None:
        with self._trava:
            falhas = self._falhas.get(chave, 0) + 1
            if falhas >= self._maximo:
                self._bloqueado_ate[chave] = self._relogio() + self._bloqueio
                falhas = 0
            self._falhas[chave] = falhas

    def registrar_sucesso(self, chave: str) -> None:
        with self._trava:
            self._falhas.pop(chave, None)


class ServicoLogin:
    """Confere as credenciais e abre a sessão do administrador."""

    def __init__(
        self,
        administradores: RepositorioAdministradores,
        sessoes: GerenciadorSessoes,
        limitador: LimitadorTentativasLogin,
    ) -> None:
        self._administradores = administradores
        self._sessoes = sessoes
        self._limitador = limitador

    def entrar(self, email: str, senha: str) -> Tuple[str, SessaoAdmin]:
        """Devolve (token, sessão) ou levanta CredenciaisInvalidasErro / LoginBloqueadoErro."""
        chave = (email or "").strip().lower()
        espera = self._limitador.segundos_restantes(chave)
        if espera:
            raise LoginBloqueadoErro(espera)
        administrador = self._administradores.buscar_por_email(chave)
        if not credenciais_conferem(administrador, senha or ""):
            self._limitador.registrar_falha(chave)
            raise CredenciaisInvalidasErro("Credenciais inválidas")
        self._limitador.registrar_sucesso(chave)
        return self._sessoes.criar(administrador)
