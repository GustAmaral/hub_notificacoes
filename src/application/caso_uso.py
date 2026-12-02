"""Caso de uso EnviarNotificacao — orquestra o fluxo de envio (UC01).

Responsabilidades: validar autenticação e payload, rotear para o
adaptador de canal, formatar e enviar, e registrar a tentativa de
entrega. Cada etapa é delegada a um método curto e coeso, evitando
Classes Grandes e Métodos Longos.
"""

from __future__ import annotations

import time
from typing import Dict, Set

from src.application.dto import EntradaNotificacao, ResultadoEnvio, SaidaNotificacao
from src.domain.entidades import Notificacao, StatusNotificacao, Tentativa, StatusTentativa
from src.domain.excecoes import (
    ChaveInvalidaErro,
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
        chaves_validas: Set[str],
    ) -> None:
        self._repositorio = repositorio
        self._adaptadores = adaptadores
        self._chaves_validas = chaves_validas

    def executar(self, entrada: EntradaNotificacao) -> SaidaNotificacao:
        """Executa o fluxo completo de envio de notificação."""
        notificacao = self._aceitar(entrada)
        adaptador = self._resolver_adaptador(entrada.canal)
        resultado = self._entregar(adaptador, notificacao)
        return self._montar_resposta(notificacao.id, resultado.entregue)

    # --- etapas privadas, cada uma com uma única responsabilidade ---

    def _aceitar(self, entrada: EntradaNotificacao) -> Notificacao:
        """Valida a requisição e cria a notificação (RF01, RF02)."""
        self._validar_autenticacao(entrada.api_key)
        self._validar_payload(entrada)
        canal = self._resolver_canal(entrada.canal)
        conteudo = self._resolver_conteudo(entrada.conteudo)
        return Notificacao.nova(
            api_key=entrada.api_key,
            rota=Rota(canal=canal.valor, destino=entrada.destino),
            conteudo=conteudo.texto,
            tipo=entrada.tipo,
        )

    def _entregar(self, adaptador: CanalAdapter, notificacao: Notificacao) -> ResultadoEnvio:
        """Formata, envia e registra a tentativa (RF04, RF05, RF06)."""
        mensagem = adaptador.formatar(notificacao.conteudo, notificacao.destino)
        resultado = self._enviar(adaptador, mensagem, notificacao.destino)
        self._registrar_tentativa(notificacao.rota, resultado)
        return resultado

    def _validar_autenticacao(self, api_key: str) -> None:
        if api_key not in self._chaves_validas:
            raise ChaveInvalidaErro(f"API Key inválida ou inativa: {api_key!r}")

    def _validar_payload(self, entrada: EntradaNotificacao) -> None:
        if not entrada.destino or not entrada.destino.strip():
            raise PayloadIncompletoErro("Campo 'destino' é obrigatório")
        if not entrada.conteudo or not entrada.conteudo.strip():
            raise PayloadIncompletoErro("Campo 'conteudo' é obrigatório")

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
            sucesso = adaptador.enviar(mensagem, destino)
        except Exception as exc:  # provedor externo indisponível
            latencia_ms = (time.perf_counter() - inicio) * 1000
            return ResultadoEnvio(entregue=False, latencia_ms=latencia_ms, erro=str(exc))
        latencia_ms = (time.perf_counter() - inicio) * 1000
        return ResultadoEnvio(entregue=sucesso, latencia_ms=latencia_ms)

    def _registrar_tentativa(self, rota: Rota, resultado: ResultadoEnvio) -> None:
        if resultado.entregue:
            tentativa = Tentativa.registrar_sucesso(rota.canal, rota.destino, resultado.latencia_ms)
        else:
            erro = resultado.erro or "erro desconhecido"
            tentativa = Tentativa.registrar_falha(rota.canal, rota.destino, resultado.latencia_ms, erro)
        self._repositorio.salvar(tentativa)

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
