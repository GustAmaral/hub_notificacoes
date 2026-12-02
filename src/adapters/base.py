"""Interface base para adaptadores de canal (padrão Strategy).

Cada canal de destino implementa este contrato. O núcleo do Hub não
precisa conhecer os detalhes de nenhum provedor específico, o que
garante baixo acoplamento e permite adicionar novos canais sem alterar
o núcleo (RNF04, aberto/fechado).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional


class CanalAdapter(ABC):
    """Contrato que todo adaptador de canal deve cumprir."""

    @abstractmethod
    def supports(self, canal: str) -> bool:
        """Indica se este adaptador atende ao canal informado."""

    @abstractmethod
    def formatar(self, conteudo: str, destino: str) -> str:
        """Formata o conteúdo bruto para o protocolo do canal de destino."""

    @abstractmethod
    def enviar(self, mensagem_formatada: str, destino: str) -> bool:
        """Envia a mensagem já formatada ao provedor externo.

        Retorna True quando a entrega teve sucesso. Na falha, pode retornar
        False ou levantar uma exceção cuja mensagem explica o motivo; o caso
        de uso registra a tentativa como falha nos dois casos (RF06).
        """

    def destino_padrao(self) -> Optional[str]:
        """Destino usado quando a requisição não informa um (padrão: nenhum)."""
        return None

    def validar_destino(self, destino: str) -> None:
        """Recusa destinos que o canal não aceita (padrão: aceita qualquer um).

        Deve levantar DestinoInvalidoErro sem repetir o destino na mensagem,
        porque ele pode ser uma credencial (URL de webhook).
        """
