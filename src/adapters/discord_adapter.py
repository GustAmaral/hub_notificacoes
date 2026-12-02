"""Adaptador de envio para Discord Webhooks (RF04, RF05).

Implementa CanalAdapter. A formatação segue o payload esperado pelo
Discord (conteúdo em JSON com a chave "content") e o envio é feito com
httpx. Resposta fora de 2xx, timeout ou erro de rede viram
EntregaFalhouErro com o motivo, que o caso de uso registra na tentativa
(RF06). As mensagens de erro nunca incluem a URL do webhook, que é uma
credencial.
"""

from __future__ import annotations

import json
from typing import Optional

import httpx

from src.adapters.base import CanalAdapter
from src.domain.excecoes import EntregaFalhouErro

TIMEOUT_SEGUNDOS = 5.0


class DiscordAdapter(CanalAdapter):
    """Adaptador para o canal Discord (webhook)."""

    CANAL = "discord"

    def __init__(self, cliente: Optional[httpx.Client] = None) -> None:
        """Recebe um cliente httpx (nos testes, com MockTransport) ou cria um."""
        self._cliente = cliente or httpx.Client()

    def supports(self, canal: str) -> bool:
        return canal == self.CANAL

    def formatar(self, conteudo: str, destino: str) -> str:
        """Monta o payload JSON do Discord webhook."""
        payload = {
            "content": conteudo,
            "username": "Hub Notificacoes",
        }
        return json.dumps(payload, ensure_ascii=False)

    def enviar(self, mensagem_formatada: str, destino: str) -> bool:
        """Envia a mensagem ao webhook; 2xx é sucesso, o resto levanta EntregaFalhouErro."""
        resposta = self._postar(mensagem_formatada, destino)
        if resposta.status_code == 429:
            raise EntregaFalhouErro("Discord limitou a taxa de envio (HTTP 429)")
        if not resposta.is_success:
            raise EntregaFalhouErro(f"Discord respondeu HTTP {resposta.status_code}")
        return True

    def _postar(self, mensagem_formatada: str, destino: str) -> httpx.Response:
        try:
            return self._cliente.post(
                destino,
                content=mensagem_formatada.encode("utf-8"),
                headers={"Content-Type": "application/json"},
                timeout=TIMEOUT_SEGUNDOS,
            )
        except httpx.TimeoutException as exc:
            raise EntregaFalhouErro(f"Discord não respondeu em {TIMEOUT_SEGUNDOS:g} s") from exc
        except httpx.HTTPError as exc:
            raise EntregaFalhouErro(f"Falha de rede ao chamar o Discord ({type(exc).__name__})") from exc
