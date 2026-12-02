"""Repositórios SQL dos cadastros: aplicações, API Keys e administradores (#113).

Mesmos contratos das versões em memória, no banco de `DATABASE_URL`: os
cadastros sobrevivem a reinícios e deploys, e uma chave gerada no painel
continua autenticando o envio depois do deploy. As regras que os
repositórios em memória garantem valem aqui também: nome de aplicação e
e-mail de administrador únicos, e chave revogada não volta a valer (RN06).
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import Engine, func, insert, select, update
from sqlalchemy.exc import IntegrityError

from src.domain.administrador import Administrador, SenhaHash
from src.domain.api_key import ApiKey, ChaveRevogadaErro, PoliticaDaChave
from src.domain.aplicacao import Aplicacao, NomeDeAplicacaoJaExisteErro, normalizar_nome
from src.infrastructure.banco import administradores, api_keys, aplicacoes
from src.infrastructure.repositorio_administradores import AdministradorJaExisteErro, RepositorioAdministradores
from src.infrastructure.repositorio_api_keys import RepositorioApiKeys
from src.infrastructure.repositorio_aplicacoes import RepositorioAplicacoes


def _texto(instante: Optional[datetime]) -> Optional[str]:
    return None if instante is None else instante.isoformat()


def _instante(texto: Optional[str]) -> Optional[datetime]:
    return None if texto is None else datetime.fromisoformat(texto)


def _gravar(engine: Engine, tabela, valores: dict) -> None:
    """Atualiza a linha do id, ou insere se ela ainda não existir."""
    with engine.begin() as conexao:
        alteradas = conexao.execute(update(tabela).where(tabela.c.id == valores["id"]).values(**valores)).rowcount
        if not alteradas:
            conexao.execute(insert(tabela).values(**valores))


class RepositorioAplicacoesSql(RepositorioAplicacoes):
    """Aplicações na tabela `aplicacoes`; o índice único em `nome_normalizado` garante o nome único."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def salvar(self, aplicacao: Aplicacao) -> None:
        valores = {
            "id": aplicacao.id, "nome": aplicacao.nome, "nome_normalizado": aplicacao.nome_normalizado,
            "descricao": aplicacao.descricao, "ativa": aplicacao.ativa, "criada_em": aplicacao.criada_em,
        }
        try:
            _gravar(self._engine, aplicacoes, valores)
        except IntegrityError as exc:
            raise NomeDeAplicacaoJaExisteErro(f"Já existe uma aplicação chamada {aplicacao.nome!r}") from exc

    def buscar_por_id(self, id_aplicacao: str) -> Optional[Aplicacao]:
        with self._engine.connect() as conexao:
            linha = conexao.execute(select(aplicacoes).where(aplicacoes.c.id == id_aplicacao)).first()
        return None if linha is None else _para_aplicacao(linha)

    def listar(self, busca: Optional[str] = None, ativa: Optional[bool] = None) -> List[Aplicacao]:
        consulta = select(aplicacoes).order_by(aplicacoes.c.nome_normalizado)
        trecho = normalizar_nome(busca or "")
        if trecho:
            consulta = consulta.where(aplicacoes.c.nome_normalizado.contains(trecho, autoescape=True))
        if ativa is not None:
            consulta = consulta.where(aplicacoes.c.ativa == ativa)
        with self._engine.connect() as conexao:
            return [_para_aplicacao(linha) for linha in conexao.execute(consulta)]


def _para_aplicacao(linha) -> Aplicacao:
    return Aplicacao(id=linha.id, nome=linha.nome, descricao=linha.descricao, ativa=bool(linha.ativa),
                     criada_em=linha.criada_em)


class RepositorioApiKeysSql(RepositorioApiKeys):
    """API Keys na tabela `api_keys`: só prefixo e hash, nunca a chave em claro (RNF03)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def salvar(self, api_key: ApiKey) -> None:
        _conferir_revogacao(self.buscar_por_id(api_key.id), api_key)
        politica = api_key.politica
        _gravar(self._engine, api_keys, {
            "id": api_key.id, "aplicacao_id": api_key.aplicacao_id, "prefixo": api_key.prefixo,
            "hash": api_key.hash, "canais": ",".join(sorted(politica.canais)),
            "limite_por_minuto": politica.limite_por_minuto, "expira_em": _texto(politica.expira_em),
            "criada_em": _texto(api_key.criada_em), "ultimo_uso": _texto(api_key.ultimo_uso),
            "revogada_em": _texto(api_key.revogada_em),
        })

    def buscar_por_id(self, id_chave: str) -> Optional[ApiKey]:
        return self._buscar(api_keys.c.id == id_chave)

    def buscar_por_hash(self, hash_chave: str) -> Optional[ApiKey]:
        return self._buscar(api_keys.c.hash == hash_chave)

    def listar(self, aplicacao_id: Optional[str] = None) -> List[ApiKey]:
        consulta = select(api_keys).order_by(api_keys.c.criada_em.desc())
        if aplicacao_id is not None:
            consulta = consulta.where(api_keys.c.aplicacao_id == aplicacao_id)
        with self._engine.connect() as conexao:
            return [_para_api_key(linha) for linha in conexao.execute(consulta)]

    def _buscar(self, condicao) -> Optional[ApiKey]:
        with self._engine.connect() as conexao:
            linha = conexao.execute(select(api_keys).where(condicao)).first()
        return None if linha is None else _para_api_key(linha)


def _conferir_revogacao(atual: Optional[ApiKey], nova: ApiKey) -> None:
    """RN06: chave revogada não volta a valer e a data da revogação não muda."""
    if atual is None or not atual.revogada:
        return
    if not nova.revogada:
        raise ChaveRevogadaErro("Chave revogada não pode ser reativada (RN06)")
    if nova.revogada_em != atual.revogada_em:
        raise ChaveRevogadaErro("A data de revogação não pode mudar")


def _para_api_key(linha) -> ApiKey:
    politica = PoliticaDaChave(canais=frozenset(linha.canais.split(",")), limite_por_minuto=linha.limite_por_minuto,
                               expira_em=_instante(linha.expira_em))
    return ApiKey(id=linha.id, aplicacao_id=linha.aplicacao_id, prefixo=linha.prefixo, hash=linha.hash,
                  politica=politica, criada_em=_instante(linha.criada_em), ultimo_uso=_instante(linha.ultimo_uso),
                  revogada_em=_instante(linha.revogada_em))


class RepositorioAdministradoresSql(RepositorioAdministradores):
    """Administradores na tabela `administradores`; o e-mail é único e fica em minúsculas."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def salvar(self, administrador: Administrador) -> None:
        valores = {"id": administrador.id, "email": administrador.email.lower(),
                   "senha_hash": administrador.senha_hash.valor, "criado_em": administrador.criado_em}
        try:
            with self._engine.begin() as conexao:
                conexao.execute(insert(administradores).values(**valores))
        except IntegrityError as exc:
            raise AdministradorJaExisteErro("Já existe um administrador com este e-mail") from exc

    def buscar_por_email(self, email: str) -> Optional[Administrador]:
        consulta = select(administradores).where(administradores.c.email == (email or "").strip().lower())
        with self._engine.connect() as conexao:
            linha = conexao.execute(consulta).first()
        if linha is None:
            return None
        return Administrador(id=linha.id, email=linha.email, senha_hash=SenhaHash(linha.senha_hash),
                             criado_em=linha.criado_em)

    def contar(self) -> int:
        with self._engine.connect() as conexao:
            return conexao.execute(select(func.count()).select_from(administradores)).scalar_one()
