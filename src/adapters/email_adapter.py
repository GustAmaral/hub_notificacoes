"""Adaptador de envio para E-mail (RF04, RF05).

Com SMTP_HOST configurado, envia de verdade por smtplib (biblioteca padrão).
Sem ele, o envio continua simulado, como no MVP. Falhas do servidor SMTP
viram EntregaFalhouErro com um motivo que nunca inclui a senha nem o
endereço do destinatário (RF06).
"""

from __future__ import annotations

import os
import smtplib
import ssl
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import Parser
from typing import Callable, Mapping, Optional

from src.adapters.base import CanalAdapter
from src.domain.excecoes import DestinoInvalidoErro, EntregaFalhouErro
from src.domain.value_objects import Email

TIMEOUT_SEGUNDOS = 10.0
ASSUNTO = "Notificacao do Hub"
REMETENTE_SIMULADO = "Hub Notificacoes <nao-responda@hub.local>"
SEGURANCAS = ("starttls", "ssl", "nenhuma")


@dataclass(frozen=True)
class ConfigSmtp:
    """Servidor SMTP lido das variáveis SMTP_* (ver docs/API.md)."""

    host: str
    porta: int
    usuario: str
    senha: str = field(repr=False)  # credencial: fora de logs e tracebacks
    remetente: str
    seguranca: str

    @classmethod
    def do_ambiente(cls, ambiente: Optional[Mapping[str, str]] = None) -> Optional["ConfigSmtp"]:
        """Devolve a configuração, ou None sem SMTP_HOST (envio simulado)."""
        ambiente = os.environ if ambiente is None else ambiente
        host = ambiente.get("SMTP_HOST", "").strip()
        if not host:
            return None
        porta = int(ambiente.get("SMTP_PORT", "").strip() or 587)
        usuario = ambiente.get("SMTP_USER", "").strip()
        padrao = "ssl" if porta == 465 else "starttls"
        seguranca = ambiente.get("SMTP_SECURITY", "").strip().lower() or padrao
        remetente = ambiente.get("SMTP_FROM", "").strip() or usuario
        if seguranca not in SEGURANCAS:
            raise ValueError(f"SMTP_SECURITY deve ser um de {SEGURANCAS}")
        if not remetente:
            raise ValueError("Defina SMTP_FROM (ou SMTP_USER) para enviar e-mails")
        return cls(host, porta, usuario, ambiente.get("SMTP_PASSWORD", ""), remetente, seguranca)


def conectar_smtp(config: ConfigSmtp) -> smtplib.SMTP:
    """Abre a conexão (SSL, STARTTLS ou sem criptografia) e faz login, se houver usuário."""
    contexto = ssl.create_default_context()
    if config.seguranca == "ssl":
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(config.host, config.porta, timeout=TIMEOUT_SEGUNDOS, context=contexto)
    else:
        smtp = smtplib.SMTP(config.host, config.porta, timeout=TIMEOUT_SEGUNDOS)
    try:
        if config.seguranca == "starttls":
            smtp.starttls(context=contexto)
        if config.usuario:
            smtp.login(config.usuario, config.senha)
    except Exception:
        smtp.close()
        raise
    return smtp


class EmailAdapter(CanalAdapter):
    """Adaptador para o canal E-mail."""

    CANAL = "email"

    def __init__(
        self,
        config: Optional[ConfigSmtp] = None,
        conectar: Callable[[ConfigSmtp], smtplib.SMTP] = conectar_smtp,
    ) -> None:
        """Sem `config`, o envio é simulado. `conectar` é trocado por um SMTP falso nos testes."""
        self._config = config
        self._conectar = conectar

    def supports(self, canal: str) -> bool:
        return canal == self.CANAL

    def validar_destino(self, destino: str) -> None:
        """Só aceita um endereço de e-mail; quebras de linha (injeção de cabeçalho) são recusadas."""
        try:
            Email(destino)
        except ValueError as exc:
            raise DestinoInvalidoErro("Destino de e-mail inválido: use um endereço como nome@dominio.com") from exc
        if not destino.isascii():
            # Sem SMTPUTF8 o envio falharia sempre depois do 202; melhor recusar no aceite.
            raise DestinoInvalidoErro("Destino de e-mail inválido: use só caracteres ASCII (sem acentos)")

    def formatar(self, conteudo: str, destino: str) -> str:
        """Monta a mensagem completa (cabeçalhos e corpo em UTF-8)."""
        mensagem = EmailMessage()
        mensagem["From"] = self._config.remetente if self._config else REMETENTE_SIMULADO
        mensagem["To"] = destino
        mensagem["Subject"] = ASSUNTO
        mensagem.set_content(conteudo)
        return mensagem.as_string()

    def enviar(self, mensagem_formatada: str, destino: str) -> bool:
        """Envia por SMTP; sem configuração, considera entregue (modo simulado)."""
        if self._config is None:
            return True
        mensagem = Parser(policy=policy.default).parsestr(mensagem_formatada)
        try:
            with self._conectar(self._config) as smtp:
                smtp.send_message(mensagem, to_addrs=[destino])
        except smtplib.SMTPAuthenticationError as exc:
            raise EntregaFalhouErro(f"Servidor SMTP recusou o login (código {exc.smtp_code})") from exc
        except smtplib.SMTPResponseException as exc:
            raise EntregaFalhouErro(f"Servidor SMTP recusou a mensagem (código {exc.smtp_code})") from exc
        except TimeoutError as exc:
            raise EntregaFalhouErro(f"Servidor SMTP não respondeu em {TIMEOUT_SEGUNDOS:g} s") from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise EntregaFalhouErro(f"Falha ao falar com o servidor SMTP ({type(exc).__name__})") from exc
        return True
