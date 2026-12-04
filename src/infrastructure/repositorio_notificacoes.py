"""Repositório de notificações e das suas entregas (épico 4, #77).

Uma notificação gera uma Entrega por canal (#76); cada Entrega guarda o
estado da máquina de estados do F1 e é regravada a cada transição. As
tentativas de cada entrega ficam no repositório de tentativas, ligadas
pelo `entrega_id`. Contrato e versão em memória; a versão SQL está em
`repositorio_notificacoes_sql.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from src.domain.entidades import Notificacao
from src.domain.entrega import Entrega, EstadoEntrega


@dataclass(frozen=True)
class FiltroNotificacoes:
    """Filtros da lista (Q01). Datas inclusivas, em UTC; página começa em 1."""

    aplicacao_id: Optional[str] = None
    canal: Optional[str] = None
    estado: Optional[EstadoEntrega] = None
    de: Optional[date] = None
    ate: Optional[date] = None
    pagina: int = 1
    por_pagina: int = 20

    @property
    def desde(self) -> Optional[str]:
        """Início do período como texto ISO, comparável com `criada_em`."""
        return None if self.de is None else self.de.isoformat()

    @property
    def antes_de(self) -> Optional[str]:
        """Dia seguinte ao fim do período (exclusivo)."""
        return None if self.ate is None else (self.ate + timedelta(days=1)).isoformat()

    def aceita_entregas(self, entregas: List[Entrega]) -> bool:
        """Canal e estado valem por entrega: basta uma entrega que case com os dois."""
        if self.canal is None and self.estado is None:
            return True
        return any((self.canal in (None, e.rota.canal)) and (self.estado in (None, e.estado)) for e in entregas)


NotificacaoComEntregas = Tuple[Notificacao, List[Entrega]]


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

    def listar(self, filtro: FiltroNotificacoes) -> Tuple[List[NotificacaoComEntregas], int]:  # pragma: no cover
        """Página de notificações (mais novas primeiro) com as entregas de cada uma, e o total filtrado."""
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

    def listar(self, filtro: FiltroNotificacoes) -> Tuple[List[NotificacaoComEntregas], int]:
        todas = sorted(self._notificacoes.values(), key=lambda n: n.criada_em, reverse=True)
        casam = [(n, self.entregas_da_notificacao(n.id)) for n in todas if _no_periodo(n, filtro)]
        casam = [(n, e) for n, e in casam if filtro.aplicacao_id in (None, n.aplicacao_id) and filtro.aceita_entregas(e)]
        inicio = (filtro.pagina - 1) * filtro.por_pagina
        return casam[inicio : inicio + filtro.por_pagina], len(casam)


def _no_periodo(notificacao: Notificacao, filtro: FiltroNotificacoes) -> bool:
    criada = notificacao.criada_em
    return (filtro.desde is None or criada >= filtro.desde) and (filtro.antes_de is None or criada < filtro.antes_de)
