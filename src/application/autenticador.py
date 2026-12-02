"""Autenticação do POST /notificacoes pela API Key persistida (épico 3, #73).

Ordem das checagens, cada uma com sua resposta:

1. chave inexistente, revogada ou expirada → ChaveInvalidaErro (401, RN01, RN06);
2. aplicação inexistente ou desativada → ChaveInvalidaErro (401; desativar a
   aplicação invalida todas as suas chaves);
3. canal fora da política da chave → CanalNaoPermitidoErro (403, RN02, D2);
4. acima do limite por minuto da chave → LimiteExcedidoErro (429 com Retry-After, #74).

Só depois disso o uso é registrado (`ultimo_uso`, consulta Q06). A chave em
claro nunca é guardada: procura-se pelo hash, e a notificação recebe só o
prefixo (RNF03).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from src.application.limitador import LimitadorDeRequisicoes
from src.domain.api_key import ApiKey, hash_da_chave
from src.domain.excecoes import CanalNaoPermitidoErro, ChaveInvalidaErro, HubNotificacoesErro
from src.domain.value_objects import Canal
from src.infrastructure.repositorio_api_keys import RepositorioApiKeys
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoes

MENSAGEM_401 = "API Key inválida, revogada, expirada ou de aplicação inativa"


class LimiteExcedidoErro(HubNotificacoesErro):
    """A chave passou do limite de requisições por minuto (429)."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Limite de requisições da chave excedido; tente de novo em {retry_after} s")
        self.retry_after = retry_after


def _agora() -> datetime:
    return datetime.now(timezone.utc)


class AutenticadorDeChaves:
    """Decide se uma requisição com X-API-Key pode enviar para o canal pedido."""

    def __init__(
        self,
        *,
        chaves: RepositorioApiKeys,
        aplicacoes: RepositorioAplicacoes,
        limitador: LimitadorDeRequisicoes,
        relogio: Callable[[], datetime] = _agora,
    ) -> None:
        self._chaves = chaves
        self._aplicacoes = aplicacoes
        self._limitador = limitador
        self._relogio = relogio

    def autenticar(self, chave_em_claro: str, canal: str) -> ApiKey:
        """Devolve a ApiKey (com o uso registrado) ou levanta o erro da checagem que falhou."""
        agora = self._relogio()
        api_key = self._chave_valida(chave_em_claro, agora)
        self._exigir_canal_permitido(api_key, canal)
        decisao = self._limitador.consumir(api_key.id, api_key.politica.limite_por_minuto)
        if not decisao.permitido:
            raise LimiteExcedidoErro(decisao.retry_after)
        usada = api_key.registrar_uso(agora)
        self._chaves.salvar(usada)
        return usada

    def _chave_valida(self, chave_em_claro: str, agora: datetime) -> ApiKey:
        api_key = self._chaves.buscar_por_hash(hash_da_chave(chave_em_claro))
        if api_key is None or not api_key.pode_autenticar(agora):
            raise ChaveInvalidaErro(MENSAGEM_401)
        aplicacao = self._aplicacoes.buscar_por_id(api_key.aplicacao_id)
        if aplicacao is None or not aplicacao.chaves_validas:
            raise ChaveInvalidaErro(MENSAGEM_401)
        return api_key

    @staticmethod
    def _exigir_canal_permitido(api_key: ApiKey, canal: str) -> None:
        try:
            nome = Canal(canal or "").valor
        except ValueError:
            return  # canal que o Hub não suporta: o caso de uso responde 400
        if not api_key.permite_canal(nome):
            raise CanalNaoPermitidoErro(f"A chave não permite o canal {nome!r} (RN02)")
