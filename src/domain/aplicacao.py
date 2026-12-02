"""Aplicação cliente do Hub (épico 3, #68).

Cada sistema que envia notificações é uma Aplicacao, dona das suas API
Keys. Regra de negócio: desativar a aplicação invalida todas as suas
chaves. A invalidação é dinâmica: chave de aplicação inativa não
autentica (ver `chaves_validas`), e volta a valer se a aplicação for
reativada. Revogar uma chave, ao contrário, é definitivo (RN06, #71).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from src.domain.excecoes import HubNotificacoesErro

TAMANHO_MAXIMO_NOME = 80
TAMANHO_MAXIMO_DESCRICAO = 500


class NomeDeAplicacaoJaExisteErro(HubNotificacoesErro):
    """Já existe outra aplicação com este nome (sem diferenciar maiúsculas)."""


def normalizar_nome(nome: str) -> str:
    """Chave de unicidade do nome: sem espaços sobrando e sem diferenciar maiúsculas."""
    return " ".join((nome or "").split()).casefold()


def _validar_nome(nome: str) -> str:
    limpo = " ".join((nome or "").split())
    if not limpo:
        raise ValueError("O nome da aplicação é obrigatório")
    if len(limpo) > TAMANHO_MAXIMO_NOME:
        raise ValueError(f"O nome da aplicação pode ter no máximo {TAMANHO_MAXIMO_NOME} caracteres")
    return limpo


def _validar_descricao(descricao: str) -> str:
    limpa = (descricao or "").strip()
    if len(limpa) > TAMANHO_MAXIMO_DESCRICAO:
        raise ValueError(f"A descrição pode ter no máximo {TAMANHO_MAXIMO_DESCRICAO} caracteres")
    return limpa


@dataclass(frozen=True)
class Aplicacao:
    """Sistema cliente que envia notificações. Imutável: mudanças devolvem uma cópia."""

    id: str
    nome: str
    descricao: str
    ativa: bool
    criada_em: str

    @classmethod
    def nova(cls, nome: str, descricao: str = "") -> "Aplicacao":
        return cls(
            id=str(uuid4()),
            nome=_validar_nome(nome),
            descricao=_validar_descricao(descricao),
            ativa=True,
            criada_em=datetime.now(timezone.utc).isoformat(),
        )

    def editar(self, nome: str, descricao: str) -> "Aplicacao":
        return dataclasses.replace(self, nome=_validar_nome(nome), descricao=_validar_descricao(descricao))

    def ativar(self) -> "Aplicacao":
        return dataclasses.replace(self, ativa=True)

    def desativar(self) -> "Aplicacao":
        """Desativa a aplicação; com isso nenhuma das suas chaves autentica mais."""
        return dataclasses.replace(self, ativa=False)

    @property
    def chaves_validas(self) -> bool:
        """Se as chaves desta aplicação podem autenticar (falso quando desativada)."""
        return self.ativa

    @property
    def nome_normalizado(self) -> str:
        return normalizar_nome(self.nome)
