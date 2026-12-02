"""Testes do envio real de e-mail por SMTP (B8), sempre com SMTP falso.

Rastreabilidade: RF04 (formatação), RF05 (envio ao provedor), RF06
(falha registrada com motivo) e RNF03 (configuração só por variáveis).
"""

import smtplib
from email import policy
from email.parser import Parser

import pytest

from src.adapters import email_adapter
from src.adapters.email_adapter import ConfigSmtp, EmailAdapter, conectar_smtp
from src.application.caso_uso import EnviarNotificacao
from src.application.dto import EntradaNotificacao
from src.domain.excecoes import DestinoInvalidoErro, EntregaFalhouErro
from src.infrastructure.repositorio_tentativas import RepositorioTentativasEmMemoria

CONFIG = ConfigSmtp(
    host="smtp.exemplo.com", porta=587, usuario="hub@exemplo.com", senha="senha-secreta",
    remetente="Hub <hub@exemplo.com>", seguranca="starttls",
)


class SmtpFalso:
    """Imita smtplib.SMTP: guarda as mensagens e pode falhar no envio."""

    def __init__(self, falha=None):
        self.falha = falha
        self.enviadas = []
        self.fechado = False

    def __call__(self, config):
        self.config = config
        return self

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        self.fechado = True

    def send_message(self, mensagem, to_addrs=None):
        if self.falha:
            raise self.falha
        self.enviadas.append((mensagem, to_addrs))


class TestConfigDoAmbiente:
    def test_sem_smtp_host_o_envio_fica_simulado(self):
        assert ConfigSmtp.do_ambiente({}) is None
        assert ConfigSmtp.do_ambiente({"SMTP_HOST": "  "}) is None

    def test_le_as_variaveis_com_padroes(self):
        config = ConfigSmtp.do_ambiente({"SMTP_HOST": "smtp.x.com", "SMTP_USER": "eu@x.com", "SMTP_PASSWORD": "s"})
        assert config == ConfigSmtp("smtp.x.com", 587, "eu@x.com", "s", "eu@x.com", "starttls")

    def test_porta_465_usa_ssl_e_smtp_from_tem_prioridade(self):
        config = ConfigSmtp.do_ambiente({"SMTP_HOST": "h", "SMTP_PORT": "465", "SMTP_FROM": "Hub <a@b.com>"})
        assert (config.porta, config.seguranca, config.remetente) == (465, "ssl", "Hub <a@b.com>")

    def test_configuracao_invalida_falha_cedo(self):
        with pytest.raises(ValueError, match="SMTP_SECURITY"):
            ConfigSmtp.do_ambiente({"SMTP_HOST": "h", "SMTP_FROM": "a@b.com", "SMTP_SECURITY": "talvez"})
        with pytest.raises(ValueError, match="SMTP_FROM"):
            ConfigSmtp.do_ambiente({"SMTP_HOST": "h"})


class TestEnvio:
    def test_envia_mensagem_com_remetente_destinatario_assunto_e_acentos(self):
        smtp = SmtpFalso()
        adaptador = EmailAdapter(CONFIG, conectar=smtp)

        texto = adaptador.formatar("Olá, ação concluída!", "ana@exemplo.com")
        assert adaptador.enviar(texto, "ana@exemplo.com") is True

        [(mensagem, destinatarios)] = smtp.enviadas
        assert destinatarios == ["ana@exemplo.com"]
        assert (mensagem["From"], mensagem["To"]) == ("Hub <hub@exemplo.com>", "ana@exemplo.com")
        assert mensagem["Subject"] == "Notificacao do Hub"
        assert mensagem.get_content().strip() == "Olá, ação concluída!"
        assert smtp.fechado is True

    def test_sem_configuracao_nao_abre_conexao(self):
        def nao_conectar(config):
            raise AssertionError("não deveria conectar")

        assert EmailAdapter(conectar=nao_conectar).enviar("qualquer", "a@b.com") is True

    @pytest.mark.parametrize(
        "falha, motivo",
        [
            (smtplib.SMTPAuthenticationError(535, b"auth failed"), "recusou o login (código 535)"),
            (smtplib.SMTPRecipientsRefused({"ana@exemplo.com": (550, b"no")}), "SMTPRecipientsRefused"),
            (smtplib.SMTPDataError(554, b"spam"), "recusou a mensagem (código 554)"),
            (TimeoutError("timed out"), "não respondeu em 10 s"),
            (ConnectionRefusedError(111, "refused"), "ConnectionRefusedError"),
        ],
    )
    def test_falhas_viram_erro_com_motivo_sem_dados_sensiveis(self, falha, motivo):
        adaptador = EmailAdapter(CONFIG, conectar=SmtpFalso(falha))
        texto = adaptador.formatar("Olá", "ana@exemplo.com")

        with pytest.raises(EntregaFalhouErro) as erro:
            adaptador.enviar(texto, "ana@exemplo.com")

        assert motivo in str(erro.value)
        assert "ana@exemplo.com" not in str(erro.value) and "senha-secreta" not in str(erro.value)

    def test_falha_fica_registrada_no_historico(self):
        repositorio = RepositorioTentativasEmMemoria()
        caso_uso = EnviarNotificacao(
            repositorio=repositorio,
            adaptadores={"email": EmailAdapter(CONFIG, conectar=SmtpFalso(smtplib.SMTPDataError(554, b"x")))},
            chaves_validas={"k"},
        )
        entrada = EntradaNotificacao(api_key="k", canal="email", destino="ana@exemplo.com", conteudo="Olá", tipo="t")

        saida = caso_uso.executar(entrada)

        assert saida.status == "aceito_com_falha"
        assert repositorio.listar()[0].erro == "Servidor SMTP recusou a mensagem (código 554)"


class TestDestino:
    @pytest.mark.parametrize(
        "destino",
        ["ana", "ana@", "ana@exemplo", "ana@exemplo.com\nBcc: vitima@exemplo.com", "a b@exemplo.com"],
    )
    def test_recusa_enderecos_invalidos_e_injecao_de_cabecalho(self, destino):
        with pytest.raises(DestinoInvalidoErro):
            EmailAdapter().validar_destino(destino)

    def test_aceita_endereco_valido(self):
        EmailAdapter().validar_destino("ana.silva+hub@exemplo.com.br")

    @pytest.mark.parametrize("destino", ["joão@exemplo.com", "ana@exemplo.com.bŕ"])
    def test_recusa_endereco_com_acento_no_aceite(self, destino):
        # Sem SMTPUTF8 a entrega falharia sempre, depois de já ter respondido 202.
        with pytest.raises(DestinoInvalidoErro, match="ASCII"):
            EmailAdapter().validar_destino(destino)

    def test_repr_da_configuracao_nao_mostra_a_senha(self):
        assert CONFIG.senha
        assert CONFIG.senha not in repr(CONFIG)
        assert CONFIG.host in repr(CONFIG)

    def test_mensagem_formatada_e_rfc_valida(self):
        texto = EmailAdapter().formatar("Corpo", "ana@exemplo.com")
        mensagem = Parser(policy=policy.default).parsestr(texto)
        assert mensagem["To"] == "ana@exemplo.com" and mensagem.get_content().strip() == "Corpo"


class TestConexao:
    class SmtpRegistrador:
        def __init__(self, host, porta, timeout=None, context=None):
            self.chamadas = [("conectar", host, porta, timeout, context is not None)]
            TestConexao.ultimo = self

        def starttls(self, context=None):
            self.chamadas.append(("starttls",))

        def login(self, usuario, senha):
            self.chamadas.append(("login", usuario))
            if senha == "errada":
                raise smtplib.SMTPAuthenticationError(535, b"no")

        def close(self):
            self.chamadas.append(("close",))

    def test_starttls_e_login(self, monkeypatch):
        monkeypatch.setattr(email_adapter.smtplib, "SMTP", self.SmtpRegistrador)
        conectar_smtp(CONFIG)
        assert self.ultimo.chamadas == [
            ("conectar", "smtp.exemplo.com", 587, 10.0, False), ("starttls",), ("login", "hub@exemplo.com"),
        ]

    def test_ssl_usa_smtp_ssl_sem_starttls(self, monkeypatch):
        monkeypatch.setattr(email_adapter.smtplib, "SMTP_SSL", self.SmtpRegistrador)
        conectar_smtp(ConfigSmtp("h", 465, "", "", "a@b.com", "ssl"))
        assert self.ultimo.chamadas == [("conectar", "h", 465, 10.0, True)]

    def test_login_errado_fecha_a_conexao(self, monkeypatch):
        monkeypatch.setattr(email_adapter.smtplib, "SMTP", self.SmtpRegistrador)
        config = ConfigSmtp("h", 587, "eu", "errada", "a@b.com", "nenhuma")
        with pytest.raises(smtplib.SMTPAuthenticationError):
            conectar_smtp(config)
        assert self.ultimo.chamadas[-1] == ("close",)
