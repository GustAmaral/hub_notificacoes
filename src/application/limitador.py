"""Limite de requisições por API Key (épico 3, #74).

Janela deslizante de 60 s por chave: guarda o instante de cada requisição
aceita e, antes de aceitar outra, descarta as que já saíram da janela.
Acima do limite da chave, a requisição é recusada e `retry_after` diz em
quantos segundos a mais antiga sai da janela (vira o header Retry-After do
429). O relógio é injetável para os testes.

O estado fica em memória, por processo: basta para uma instância (Render).
Com várias instâncias, cada uma contaria separado e o limite efetivo se
multiplicaria; aí o contador teria de ir para um armazenamento comum.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Deque, Dict

JANELA_SEGUNDOS = 60.0


@dataclass(frozen=True)
class DecisaoDeLimite:
    """Resultado de uma consulta ao limitador."""

    permitido: bool
    restantes: int
    retry_after: int = 0  # segundos inteiros, arredondados para cima; 0 quando permitido


class LimitadorDeRequisicoes:
    """Conta requisições por chave numa janela deslizante."""

    def __init__(self, janela_segundos: float = JANELA_SEGUNDOS, relogio: Callable[[], float] = time.monotonic) -> None:
        if janela_segundos <= 0:
            raise ValueError("A janela precisa ser maior que zero")
        self._janela = janela_segundos
        self._relogio = relogio
        self._aceitas: Dict[str, Deque[float]] = {}
        self._trava = threading.Lock()  # rotas síncronas rodam em threads do pool

    def consumir(self, chave_id: str, limite: int) -> DecisaoDeLimite:
        """Registra a requisição se couber no limite; senão, diz quanto esperar."""
        if limite < 1:
            raise ValueError("O limite precisa ser maior que zero")
        agora = self._relogio()
        with self._trava:
            aceitas = self._descartar_antigas(chave_id, agora)
            if len(aceitas) >= limite:
                espera = aceitas[0] + self._janela - agora
                return DecisaoDeLimite(permitido=False, restantes=0, retry_after=max(1, math.ceil(espera)))
            aceitas.append(agora)
            return DecisaoDeLimite(permitido=True, restantes=limite - len(aceitas))

    def esquecer(self, chave_id: str) -> None:
        """Apaga o histórico de uma chave (por exemplo, ao revogá-la)."""
        with self._trava:
            self._aceitas.pop(chave_id, None)

    def _descartar_antigas(self, chave_id: str, agora: float) -> Deque[float]:
        aceitas = self._aceitas.setdefault(chave_id, deque())
        while aceitas and aceitas[0] <= agora - self._janela:
            aceitas.popleft()
        return aceitas
