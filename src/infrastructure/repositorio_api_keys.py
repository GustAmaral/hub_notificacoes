"""Repositório de API Keys (épico 3, #71).

Contrato e versão em memória. Guarda só o prefixo e o hash de cada chave;
a autenticação (#73) procura pelo hash. O repositório também impede que
uma chave revogada volte a valer (RN06), mesmo que alguém grave uma cópia
"des-revogada" dela. A versão em banco segue o mesmo contrato e entra com
o #62.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.domain.api_key import ApiKey, ChaveRevogadaErro


class RepositorioApiKeys:
    """Contrato do repositório de API Keys."""

    def salvar(self, api_key: ApiKey) -> None:  # pragma: no cover - contrato
        """Grava ou atualiza (pelo id). Levanta ChaveRevogadaErro ao tentar reativar uma revogada."""
        raise NotImplementedError

    def buscar_por_id(self, id_chave: str) -> Optional[ApiKey]:  # pragma: no cover - contrato
        raise NotImplementedError

    def buscar_por_hash(self, hash_chave: str) -> Optional[ApiKey]:  # pragma: no cover - contrato
        raise NotImplementedError

    def listar(self, aplicacao_id: Optional[str] = None) -> List[ApiKey]:  # pragma: no cover - contrato
        """Chaves da mais nova para a mais antiga, opcionalmente de uma aplicação."""
        raise NotImplementedError


class RepositorioApiKeysEmMemoria(RepositorioApiKeys):
    """API Keys guardadas em memória, indexadas pelo id e pelo hash."""

    def __init__(self) -> None:
        self._por_id: Dict[str, ApiKey] = {}

    def salvar(self, api_key: ApiKey) -> None:
        atual = self._por_id.get(api_key.id)
        if atual is not None and atual.revogada and not api_key.revogada:
            raise ChaveRevogadaErro("Chave revogada não pode ser reativada (RN06)")
        if atual is not None and atual.revogada and api_key.revogada_em != atual.revogada_em:
            raise ChaveRevogadaErro("A data de revogação não pode mudar")
        self._por_id[api_key.id] = api_key

    def buscar_por_id(self, id_chave: str) -> Optional[ApiKey]:
        return self._por_id.get(id_chave)

    def buscar_por_hash(self, hash_chave: str) -> Optional[ApiKey]:
        return next((chave for chave in self._por_id.values() if chave.hash == hash_chave), None)

    def listar(self, aplicacao_id: Optional[str] = None) -> List[ApiKey]:
        chaves = [c for c in self._por_id.values() if aplicacao_id in (None, c.aplicacao_id)]
        return sorted(chaves, key=lambda chave: chave.criada_em, reverse=True)
