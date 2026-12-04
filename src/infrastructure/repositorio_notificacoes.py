"""Repositório de notificações e das suas entregas (épico 4, #77).

Uma notificação gera uma Entrega por canal (#76); cada Entrega guarda o
estado da máquina de estados do F1 e é regravada a cada transição. As
tentativas de cada entrega ficam no repositório de tentativas, ligadas
pelo `entrega_id`. Contrato e versão em memória; a versão SQL está em
`repositorio_notificacoes_sql.py`.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.domain.entidades import Notificacao
from src.domain.entrega import Entrega


class RepositorioNotificacoes:
    """Contrato do repositório de notificações e entregas."""

    def salvar_notificacao(self, notificacao: Notificacao) -> None:  # pragma: no cover - contrato
        raise NotImplementedError

    def buscar_notificacao(self, id_notificacao: str) -> Optional[Notificacao]:  # pragma: no cover - contrato
        raise NotImplementedError

    def salvar_entrega(self, entrega: Entrega) -> None:  # pragma: no cover - contrato
        """Grava a entrega nova ou o novo estado de uma existente (pelo id)."""
        raise NotImplementedError

    def buscar_entrega(self, id_entrega: str) -> Optional[Entrega]:  # pragma: no cover - contrato
        raise NotImplementedError

    def entregas_da_notificacao(self, id_notificacao: str) -> List[Entrega]:  # pragma: no cover - contrato
        """Entregas de uma notificação, na ordem em que foram criadas."""
        raise NotImplementedError


class RepositorioNotificacoesEmMemoria(RepositorioNotificacoes):
    """Notificações e entregas em dicionários; a ordem de inserção é a ordem de criação."""

    def __init__(self) -> None:
        self._notificacoes: Dict[str, Notificacao] = {}
        self._entregas: Dict[str, Entrega] = {}

    def salvar_notificacao(self, notificacao: Notificacao) -> None:
        self._notificacoes[notificacao.id] = notificacao

    def buscar_notificacao(self, id_notificacao: str) -> Optional[Notificacao]:
        return self._notificacoes.get(id_notificacao)

    def salvar_entrega(self, entrega: Entrega) -> None:
        self._entregas[entrega.id] = entrega

    def buscar_entrega(self, id_entrega: str) -> Optional[Entrega]:
        return self._entregas.get(id_entrega)

    def entregas_da_notificacao(self, id_notificacao: str) -> List[Entrega]:
        return [e for e in self._entregas.values() if e.notificacao_id == id_notificacao]
