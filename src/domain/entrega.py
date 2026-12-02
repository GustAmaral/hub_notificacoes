"""Entrega de uma notificação a um canal e sua máquina de estados (épico 4, #76).

Uma notificação gera uma Entrega por canal, e cada Entrega segue a máquina
de estados do F1 (figura 4, `04_estados_notificacao.puml`); o F1 (seção 6)
aplica a máquina a cada Entrega porque cada canal pode ter um resultado
diferente. Os estados são os de `StatusNotificacao`:

    Recebida      → Enfileirada (validação ok) | Rejeitada (chave ou payload inválido)
    Enfileirada   → EmEnvio (despacho) | Cancelada
    EmEnvio       → Entregue (confirmação do provedor) | Falhou (erro do provedor)
    Falhou        → Reagendada [tentativas < máximo] | FalhaDefinitiva [tentativas = máximo]
                    | Reagendada (reenvio manual)
    FalhaDefinitiva → Reagendada (só reenvio manual, RN05) | Cancelada
    Reagendada    → EmEnvio (horário de reenvio) | Cancelada
    Entregue, Rejeitada e Cancelada são finais: não mudam nem reenviam (RN04).

Toda mudança passa por `_ir_para`, que recusa o que não está na tabela com
TransicaoInvalidaErro. A Entrega é imutável: cada transição devolve uma cópia.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, FrozenSet, Optional
from uuid import uuid4

from src.domain.entidades import StatusNotificacao as EstadoEntrega
from src.domain.excecoes import HubNotificacoesErro
from src.domain.value_objects import Rota


class TransicaoInvalidaErro(HubNotificacoesErro):
    """Mudança de estado que a máquina de estados do F1 não permite."""


ESTADOS_FINAIS: FrozenSet[EstadoEntrega] = frozenset(
    {EstadoEntrega.ENTREGUE, EstadoEntrega.REJEITADA, EstadoEntrega.CANCELADA}
)
# Aparecem em "Pendentes de reenvio" (E08).
ESTADOS_PENDENTES: FrozenSet[EstadoEntrega] = frozenset(
    {EstadoEntrega.FALHOU, EstadoEntrega.REAGENDADA, EstadoEntrega.FALHA_DEFINITIVA}
)

TRANSICOES: Dict[EstadoEntrega, FrozenSet[EstadoEntrega]] = {
    EstadoEntrega.RECEBIDA: frozenset({EstadoEntrega.ENFILEIRADA, EstadoEntrega.REJEITADA}),
    EstadoEntrega.ENFILEIRADA: frozenset({EstadoEntrega.EM_ENVIO, EstadoEntrega.CANCELADA}),
    EstadoEntrega.EM_ENVIO: frozenset({EstadoEntrega.ENTREGUE, EstadoEntrega.FALHOU}),
    EstadoEntrega.FALHOU: frozenset({EstadoEntrega.REAGENDADA, EstadoEntrega.FALHA_DEFINITIVA}),
    EstadoEntrega.FALHA_DEFINITIVA: frozenset({EstadoEntrega.REAGENDADA, EstadoEntrega.CANCELADA}),
    EstadoEntrega.REAGENDADA: frozenset({EstadoEntrega.EM_ENVIO, EstadoEntrega.CANCELADA}),
    EstadoEntrega.ENTREGUE: frozenset(),
    EstadoEntrega.REJEITADA: frozenset(),
    EstadoEntrega.CANCELADA: frozenset(),
}


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _com_fuso(instante: datetime) -> datetime:
    if instante.tzinfo is None:
        raise ValueError("O horário precisa de fuso horário")
    return instante


@dataclass(frozen=True)
class Entrega:
    """Envio de uma notificação para um canal; `tentativas` conta as idas a EmEnvio."""

    id: str
    notificacao_id: str
    rota: Rota
    estado: EstadoEntrega
    tentativas: int
    atualizada_em: datetime
    ultimo_erro: Optional[str] = None
    proxima_tentativa_em: Optional[datetime] = None

    @classmethod
    def nova(cls, notificacao_id: str, rota: Rota) -> "Entrega":
        return cls(id=str(uuid4()), notificacao_id=notificacao_id, rota=rota,
                   estado=EstadoEntrega.RECEBIDA, tentativas=0, atualizada_em=_agora())

    @property
    def final(self) -> bool:
        return self.estado in ESTADOS_FINAIS

    @property
    def pendente(self) -> bool:
        return self.estado in ESTADOS_PENDENTES

    # --- aceite e envio ---

    def aceitar(self) -> "Entrega":
        """Validação ok: a entrega entra na fila."""
        return self._ir_para(EstadoEntrega.ENFILEIRADA)

    def rejeitar(self, motivo: str) -> "Entrega":
        """Chave ou payload inválido (401 ou 422)."""
        return self._ir_para(EstadoEntrega.REJEITADA, ultimo_erro=motivo)

    def despachar(self, agora: Optional[datetime] = None) -> "Entrega":
        """Começa uma tentativa. De Reagendada, só quando chega o horário de reenvio."""
        agora = _com_fuso(agora or _agora())
        if self.estado == EstadoEntrega.REAGENDADA and agora < self.proxima_tentativa_em:
            raise TransicaoInvalidaErro("Ainda não chegou o horário de reenvio desta entrega")
        return self._ir_para(EstadoEntrega.EM_ENVIO, tentativas=self.tentativas + 1, proxima_tentativa_em=None)

    def confirmar_entrega(self) -> "Entrega":
        return self._ir_para(EstadoEntrega.ENTREGUE, ultimo_erro=None)

    def registrar_falha(self, erro: str) -> "Entrega":
        return self._ir_para(EstadoEntrega.FALHOU, ultimo_erro=erro or "erro desconhecido")

    # --- falha, reenvio e cancelamento ---

    def reagendar(self, maximo_tentativas: int, proxima_em: datetime) -> "Entrega":
        """Reagendamento automático (UC06, #86): Reagendada enquanto tentativas < máximo (RN03), senão FalhaDefinitiva."""
        if maximo_tentativas < 1:
            raise ValueError("O máximo de tentativas precisa ser maior que zero")
        if self.estado != EstadoEntrega.FALHOU:
            # Sem isso, Falha definitiva → Reagendada (permitida só ao reenvio manual) vazaria aqui (RN05).
            raise TransicaoInvalidaErro(f"Reagendamento automático só a partir de Falhou (estado atual: {self.estado.value})")
        if self.tentativas >= maximo_tentativas:
            return self._ir_para(EstadoEntrega.FALHA_DEFINITIVA)
        return self._ir_para(EstadoEntrega.REAGENDADA, proxima_tentativa_em=_com_fuso(proxima_em))

    def reenviar_manualmente(self, proxima_em: Optional[datetime] = None) -> "Entrega":
        """Ação "Reenviar" do administrador: de Falhou ou FalhaDefinitiva para Reagendada (RN04, RN05)."""
        if self.estado not in (EstadoEntrega.FALHOU, EstadoEntrega.FALHA_DEFINITIVA):
            raise TransicaoInvalidaErro(
                f"Só entregas em Falhou ou Falha definitiva podem ser reenviadas (estado atual: {self.estado.value})"
            )
        return self._ir_para(EstadoEntrega.REAGENDADA, proxima_tentativa_em=_com_fuso(proxima_em or _agora()))

    def cancelar(self) -> "Entrega":
        return self._ir_para(EstadoEntrega.CANCELADA, proxima_tentativa_em=None)

    def _ir_para(self, destino: EstadoEntrega, **mudancas) -> "Entrega":
        if destino not in TRANSICOES[self.estado]:
            final = " (estado final)" if self.final else ""
            raise TransicaoInvalidaErro(f"Transição inválida: {self.estado.value} → {destino.value}{final}")
        return dataclasses.replace(self, estado=destino, atualizada_em=_agora(), **mudancas)
