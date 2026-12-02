"""Conexão com o banco de dados (SQLAlchemy 2, Core).

A URL vem de `DATABASE_URL`. Em produção é o PostgreSQL do Render; sem a
variável, usa o SQLite local `hub.db` (ignorado no git). O esquema é criado
na subida da aplicação. Não há Alembic no MVP: mudar uma tabela depois exige
recriá-la (ver docs/QUALIDADE.md).
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import Boolean, Column, Engine, Float, Integer, MetaData, String, Table, Text, create_engine, inspect, text
from sqlalchemy.pool import StaticPool

URL_PADRAO = "sqlite:///hub.db"

metadados = MetaData()

tentativas = Table(
    "tentativas",
    metadados,
    # `seq` guarda a ordem de gravação; o histórico lista do mais novo para o mais antigo.
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String(36), nullable=False, unique=True),
    Column("canal", String(20), nullable=False, index=True),
    Column("destino", Text, nullable=False),
    Column("status", String(20), nullable=False, index=True),
    Column("latencia_ms", Float, nullable=False),
    Column("erro", Text, nullable=True),
    Column("timestamp", String(40), nullable=False),
    Column("entrega_id", String(36), nullable=True, index=True),  # #77; nulo nas tentativas antigas
)

# Notificações e entregas (#77). Uma notificação tem uma entrega por canal.
notificacoes = Table(
    "notificacoes",
    metadados,
    Column("id", String(36), primary_key=True),
    Column("aplicacao_id", String(36), nullable=True, index=True),
    Column("api_key_prefixo", String(32), nullable=False),  # só o prefixo da chave (RNF03)
    Column("canal", String(20), nullable=False),
    Column("destino", Text, nullable=False),
    Column("conteudo", Text, nullable=False),
    Column("tipo", String(40), nullable=False),
    Column("status", String(20), nullable=False),
    Column("criada_em", String(40), nullable=False, index=True),  # ISO com microssegundos: ordena por chegada
)

entregas = Table(
    "entregas",
    metadados,
    Column("id", String(36), primary_key=True),
    Column("notificacao_id", String(36), nullable=False, index=True),
    Column("seq", Integer, nullable=False),  # ordem das entregas dentro da notificação
    Column("canal", String(20), nullable=False),
    Column("destino", Text, nullable=False),
    Column("estado", String(20), nullable=False, index=True),
    Column("tentativas", Integer, nullable=False),
    Column("atualizada_em", String(40), nullable=False),
    Column("ultimo_erro", Text, nullable=True),
    Column("proxima_tentativa_em", String(40), nullable=True),
)

# Cadastros (#113). Datas em texto ISO 8601 com fuso, como em `tentativas`,
# para valerem igual no SQLite e no PostgreSQL.
aplicacoes = Table(
    "aplicacoes",
    metadados,
    Column("id", String(36), primary_key=True),
    Column("nome", String(80), nullable=False),
    Column("nome_normalizado", String(80), nullable=False, unique=True),
    Column("descricao", Text, nullable=False),
    Column("ativa", Boolean, nullable=False),
    Column("criada_em", String(40), nullable=False),
)

api_keys = Table(
    "api_keys",
    metadados,
    Column("id", String(36), primary_key=True),
    Column("aplicacao_id", String(36), nullable=False, index=True),
    Column("prefixo", String(32), nullable=False),
    Column("hash", String(64), nullable=False, unique=True),  # SHA-256; a chave em claro nunca é gravada
    Column("canais", String(200), nullable=False),  # separados por vírgula, em ordem alfabética
    Column("limite_por_minuto", Integer, nullable=False),
    Column("expira_em", String(40), nullable=True),
    Column("criada_em", String(40), nullable=False),
    Column("ultimo_uso", String(40), nullable=True),
    Column("revogada_em", String(40), nullable=True),
)

administradores = Table(
    "administradores",
    metadados,
    Column("id", String(36), primary_key=True),
    Column("email", String(254), nullable=False, unique=True),
    Column("senha_hash", Text, nullable=False),  # scrypt$n$r$p$sal$hash; nunca a senha
    Column("criado_em", String(40), nullable=False),
)


def normalizar_url(url: Optional[str]) -> str:
    """Usa o SQLite local sem URL e põe o driver psycopg nas URLs do PostgreSQL.

    O Render entrega `postgres://...`, que o SQLAlchemy 2 não aceita, e
    `postgresql://` escolheria o driver psycopg2, que não está instalado.
    """
    url = (url or "").strip() or URL_PADRAO
    for prefixo in ("postgres://", "postgresql://"):
        if url.startswith(prefixo):
            return "postgresql+psycopg://" + url[len(prefixo):]
    return url


def criar_engine(url: Optional[str] = None) -> Engine:
    """Cria a engine para a URL informada (ou a padrão) e garante o esquema."""
    url = normalizar_url(url)
    if url.startswith("sqlite"):
        engine = _engine_sqlite(url)
    else:
        # pool_pre_ping: o Render gratuito suspende a instância e derruba conexões ociosas.
        engine = create_engine(url, pool_pre_ping=True)
    metadados.create_all(engine)
    _adicionar_colunas_novas(engine)
    return engine


# Colunas acrescentadas a tabelas que já existiam em produção. O `create_all`
# não altera tabela existente e o MVP não usa Alembic: cada coluna nova entra
# aqui, como nula, e o ALTER TABLE só roda se ela ainda faltar.
COLUNAS_NOVAS = (("tentativas", "entrega_id", "VARCHAR(36)"),)


def _adicionar_colunas_novas(engine: Engine) -> None:
    for tabela, coluna, tipo in COLUNAS_NOVAS:
        existentes = {c["name"] for c in inspect(engine).get_columns(tabela)}
        if coluna not in existentes:
            with engine.begin() as conexao:
                conexao.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}"))


def _engine_sqlite(url: str) -> Engine:
    # O envio grava em segundo plano (outra thread), então a conexão não pode ficar presa à thread.
    argumentos = {"check_same_thread": False}
    if url in ("sqlite://", "sqlite:///:memory:"):
        # Em memória, uma conexão única: senão cada thread veria um banco vazio diferente.
        return create_engine(url, connect_args=argumentos, poolclass=StaticPool)
    return create_engine(url, connect_args=argumentos)
