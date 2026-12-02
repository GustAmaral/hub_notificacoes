"""Exceções de domínio do Hub de Notificações."""

from __future__ import annotations


class HubNotificacoesErro(Exception):
    """Exceção base do domínio."""


class ChaveInvalidaErro(HubNotificacoesErro):
    """API Key inválida, inativa ou não cadastrada (RF02, RN01)."""


class PayloadIncompletoErro(HubNotificacoesErro):
    """Payload da requisição está incompleto ou mal formado (RF02)."""


class DestinoInvalidoErro(PayloadIncompletoErro):
    """Destino recusado pelo canal, como um webhook fora do Discord (A6, evita SSRF)."""


class CanalNaoPermitidoErro(HubNotificacoesErro):
    """Canal não permitido na política de acesso da API Key (RN02)."""


class CanalNaoSuportadoErro(HubNotificacoesErro):
    """Canal não possui adaptador implementado no Hub (RF03)."""


class EntregaFalhouErro(HubNotificacoesErro):
    """Provedor externo recusou a mensagem ou não respondeu a tempo (RF05)."""


class CredenciaisInvalidasErro(HubNotificacoesErro):
    """E-mail ou senha do administrador não conferem (mensagem genérica de propósito)."""


class LoginBloqueadoErro(HubNotificacoesErro):
    """Muitas senhas erradas seguidas: o login fica bloqueado por um tempo (#66)."""

    def __init__(self, segundos: int) -> None:
        super().__init__(f"Muitas tentativas inválidas. Tente de novo em {segundos} s")
        self.segundos = segundos
