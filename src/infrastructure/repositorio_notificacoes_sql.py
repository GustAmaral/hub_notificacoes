"""Repositório SQL de notificações e entregas (épico 4, #77).

Mesmo contrato da versão em memória, nas tabelas `notificacoes` e
`entregas` do banco de `DATABASE_URL`. A entrega é regravada a cada
transição da máquina de estados; a notificação é gravada uma vez.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import Engine, func, insert, select, update

from src.domain.entidades import Notificacao, StatusNotificacao
from src.domain.entrega import Entrega, EstadoEntrega
from src.domain.value_objects import Rota
from src.infrastructure.banco import entregas, notificacoes
from src.infrastructure.repositorio_notificacoes import RepositorioNotificacoes


def _texto(instante: Optional[datetime]) -> Optional[str]:
    return None if instante is None else instante.isoformat()


def _instante(texto: Optional[str]) -> Optional[datetime]:
    return None if texto is None else datetime.fromisoformat(texto)


def _proxima_posicao(conexao, notificacao_id: str) -> int:
    """Ordem da nova entrega dentro da notificação (todas nascem no mesmo aceite)."""
    consulta = select(func.coalesce(func.max(entregas.c.seq), 0)).where(entregas.c.notificacao_id == notificacao_id)
    return conexao.execute(consulta).scalar_one() + 1


class RepositorioNotificacoesSql(RepositorioNotificacoes):
    """Notificações e entregas no banco relacional (SQLAlchemy Core)."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def salvar_notificacao(self, notificacao: Notificacao) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(insert(notificacoes).values(
                id=notificacao.id, aplicacao_id=notificacao.aplicacao_id,
                api_key_prefixo=notificacao.api_key, canal=notificacao.canal, destino=notificacao.destino,
                conteudo=notificacao.conteudo, tipo=notificacao.tipo, status=notificacao.status.value,
                criada_em=notificacao.criada_em,
            ))

    def buscar_notificacao(self, id_notificacao: str) -> Optional[Notificacao]:
        with self._engine.connect() as conexao:
            linha = conexao.execute(select(notificacoes).where(notificacoes.c.id == id_notificacao)).first()
        return None if linha is None else _para_notificacao(linha)

    def salvar_entrega(self, entrega: Entrega) -> None:
        valores = {
            "canal": entrega.rota.canal, "destino": entrega.rota.destino, "estado": entrega.estado.value,
            "tentativas": entrega.tentativas, "atualizada_em": _texto(entrega.atualizada_em),
            "ultimo_erro": entrega.ultimo_erro, "proxima_tentativa_em": _texto(entrega.proxima_tentativa_em),
        }
        with self._engine.begin() as conexao:
            if conexao.execute(update(entregas).where(entregas.c.id == entrega.id).values(**valores)).rowcount:
                return
            seq = _proxima_posicao(conexao, entrega.notificacao_id)
            conexao.execute(insert(entregas).values(id=entrega.id, notificacao_id=entrega.notificacao_id, seq=seq,
                                                    **valores))

    def buscar_entrega(self, id_entrega: str) -> Optional[Entrega]:
        with self._engine.connect() as conexao:
            linha = conexao.execute(select(entregas).where(entregas.c.id == id_entrega)).first()
        return None if linha is None else _para_entrega(linha)

    def entregas_da_notificacao(self, id_notificacao: str) -> List[Entrega]:
        consulta = select(entregas).where(entregas.c.notificacao_id == id_notificacao).order_by(entregas.c.seq)
        with self._engine.connect() as conexao:
            return [_para_entrega(linha) for linha in conexao.execute(consulta)]


def _para_notificacao(linha) -> Notificacao:
    return Notificacao(id=linha.id, api_key=linha.api_key_prefixo, canal=linha.canal, destino=linha.destino,
                       conteudo=linha.conteudo, tipo=linha.tipo, status=StatusNotificacao(linha.status),
                       aplicacao_id=linha.aplicacao_id, criada_em=linha.criada_em)


def _para_entrega(linha) -> Entrega:
    return Entrega(id=linha.id, notificacao_id=linha.notificacao_id, rota=Rota(linha.canal, linha.destino),
                   estado=EstadoEntrega(linha.estado), tentativas=linha.tentativas,
                   atualizada_em=_instante(linha.atualizada_em), ultimo_erro=linha.ultimo_erro,
                   proxima_tentativa_em=_instante(linha.proxima_tentativa_em))
