"""Caso de uso EnviarNotificacao — orquestra o fluxo de envio (UC01).

Responsabilidades: validar autenticação e payload, rotear para o
adaptador de canal, formatar e enviar, e registrar a tentativa de
entrega. Cada etapa é delegada a um método curto e coeso, evitando
Classes Grandes e Métodos Longos.
"""

from __future__ import annotations

import time
from typing import Dict

from src.application.dto import EntradaNotificacao, ResultadoEnvio, SaidaNotificacao
from src.domain.entidades import Notificacao, StatusNotificacao, Tentativa, StatusTentativa
from src.domain.excecoes import (
    PayloadIncompletoErro,
    CanalNaoPermitidoErro,
    CanalNaoSuportadoErro,
)
from src.domain.value_objects import Canal, Conteudo, Rota
from src.adapters.base import CanalAdapter
from src.infrastructure.repositorio_tentativas import RepositorioTentativas


class EnviarNotificacao:
    """Caso de uso que envia uma notificação para um canal de destino."""

    def __init__(
        self,
        *,
        repositorio: RepositorioTentativas,
        adaptadores: Dict[str, CanalAdapter],
    ) -> None:
        self._repositorio = repositorio
        self._adaptadores = adaptadores

    def executar(self, entrada: EntradaNotificacao) -> SaidaNotificacao:
        """Executa o fluxo completo (aceite e entrega) de forma síncrona."""
        notificacao = self.aceitar(entrada)
        tentativa = self.entregar(notificacao)
        return self._montar_resposta(notificacao.id, tentativa.status == StatusTentativa.ENTREGUE)

    def aceitar(self, entrada: EntradaNotificacao) -> Notificacao:
        """Valida a requisição e cria a notificação, sem chamar o provedor.

        Rápido e sem rede: a API responde 202 logo depois (RNF01). Erros de
        payload ou canal sobem aqui, antes do aceite (RF02, RF03). A API Key já
        foi conferida pelo AutenticadorDeChaves (#73).
        """
        self._validar_payload(entrada)
        canal = self._resolver_canal(entrada.canal)
        conteudo = self._resolver_conteudo(entrada.conteudo)
        adaptador = self._resolver_adaptador(entrada.canal)
        rota = Rota(canal=canal.valor, destino=self._resolver_destino(adaptador, entrada))
        return Notificacao.nova(api_key=entrada.api_key, rota=rota, conteudo=conteudo.texto, tipo=entrada.tipo)

    def entregar(self, notificacao: Notificacao) -> Tentativa:
        """Formata, envia ao provedor e registra a tentativa (RF04, RF05, RF06).

        Roda depois do 202, em segundo plano; o resultado fica no histórico.
        """
        adaptador = self._resolver_adaptador(notificacao.canal)
        mensagem_formatada = adaptador.formatar(notificacao.conteudo, notificacao.destino)
        resultado = self._enviar(adaptador, mensagem_formatada, notificacao.destino)
        return self._registrar_tentativa(notificacao, resultado)

    # --- etapas privadas, cada uma com uma única responsabilidade ---

    def _validar_payload(self, entrada: EntradaNotificacao) -> None:
        if not entrada.conteudo or not entrada.conteudo.strip():
            raise PayloadIncompletoErro("Campo 'conteudo' é obrigatório")

    def _resolver_destino(self, adaptador: CanalAdapter, entrada: EntradaNotificacao) -> str:
        """Destino informado ou o padrão do canal, validado pelo adaptador (A6)."""
        destino = (entrada.destino or "").strip() or adaptador.destino_padrao()
        if not destino:
            raise PayloadIncompletoErro(f"Campo 'destino' é obrigatório para o canal {entrada.canal!r}")
        adaptador.validar_destino(destino)
        return destino

    def _resolver_canal(self, nome_canal: str) -> Canal:
        try:
            return Canal(nome_canal)
        except ValueError as exc:
            raise CanalNaoSuportadoErro(str(exc)) from exc

    def _resolver_conteudo(self, texto: str) -> Conteudo:
        try:
            return Conteudo(texto)
        except ValueError as exc:
            raise PayloadIncompletoErro(str(exc)) from exc

    def _resolver_adaptador(self, nome_canal: str) -> CanalAdapter:
        adaptador = self._adaptadores.get(nome_canal)
        if adaptador is None or not adaptador.supports(nome_canal):
            raise CanalNaoSuportadoErro(f"Nenhum adaptador para o canal: {nome_canal!r}")
        return adaptador

    def _enviar(self, adaptador: CanalAdapter, mensagem: str, destino: str) -> ResultadoEnvio:
        inicio = time.perf_counter()
        try:
            entregue, erro = adaptador.enviar(mensagem, destino), None
        except Exception as exc:  # provedor externo indisponível
            entregue, erro = False, str(exc)
        return ResultadoEnvio(entregue=entregue, latencia_ms=(time.perf_counter() - inicio) * 1000, erro=erro)

    def _registrar_tentativa(self, notificacao: Notificacao, resultado: ResultadoEnvio) -> Tentativa:
        canal, destino, latencia_ms = notificacao.canal, notificacao.destino, resultado.latencia_ms
        if resultado.entregue:
            tentativa = Tentativa.registrar_sucesso(canal, destino, latencia_ms)
        else:
            tentativa = Tentativa.registrar_falha(canal, destino, latencia_ms, resultado.erro or "erro desconhecido")
        self._repositorio.salvar(tentativa)
        return tentativa

    def _montar_resposta(self, notificacao_id: str, entregue: bool) -> SaidaNotificacao:
        if entregue:
            return SaidaNotificacao(
                status="aceito",
                mensagem="Notificação recebida e encaminhada para envio",
                notificacao_id=notificacao_id,
            )
        return SaidaNotificacao(
            status="aceito_com_falha",
            mensagem="Notificação recebida, mas a entrega ao canal falhou",
            notificacao_id=notificacao_id,
        )
