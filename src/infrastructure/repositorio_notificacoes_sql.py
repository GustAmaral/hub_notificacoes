"""Repositório SQL de notificações e entregas (épico 4, #77).

Mesmo contrato da versão em memória, nas tabelas `notificacoes` e
`entregas` do banco de `DATABASE_URL`. A entrega é regravada a cada
transição da máquina de estados; a notificação é gravada uma vez.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import Engine, and_, exists, func, insert, select, update

from src.domain.entidades import Notificacao, StatusNotificacao
from src.domain.entrega import Entrega, EstadoEntrega
from src.domain.value_objects import Rota
from src.infrastructure.banco import entregas, notificacoes
from src.infrastructure.repositorio_notificacoes import FiltroNotificacoes, NotificacaoComEntregas, RepositorioNotificacoes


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

    def listar(self, filtro: FiltroNotificacoes) -> Tuple[List[NotificacaoComEntregas], int]:
        condicoes = _condicoes(filtro)
        pagina = (select(notificacoes).where(*condicoes).order_by(notificacoes.c.criada_em.desc())
                  .limit(filtro.por_pagina).offset((filtro.pagina - 1) * filtro.por_pagina))
        with self._engine.connect() as conexao:
            total = conexao.execute(select(func.count()).select_from(notificacoes).where(*condicoes)).scalar_one()
            lidas = [_para_notificacao(linha) for linha in conexao.execute(pagina)]
            por_notificacao = _entregas_de(conexao, [n.id for n in lidas])
        return [(n, por_notificacao.get(n.id, [])) for n in lidas], total


def _condicoes(filtro: FiltroNotificacoes) -> list:
    """WHERE da lista; canal e estado valem quando alguma entrega da notificação casa com os dois."""
    condicoes = []
    if filtro.aplicacao_id is not None:
        condicoes.append(notificacoes.c.aplicacao_id == filtro.aplicacao_id)
    if filtro.desde is not None:
        condicoes.append(notificacoes.c.criada_em >= filtro.desde)
    if filtro.antes_de is not None:
        condicoes.append(notificacoes.c.criada_em < filtro.antes_de)
    da_entrega = [entregas.c.notificacao_id == notificacoes.c.id]
    if filtro.canal is not None:
        da_entrega.append(entregas.c.canal == filtro.canal)
    if filtro.estado is not None:
        da_entrega.append(entregas.c.estado == filtro.estado.value)
    if len(da_entrega) > 1:
        condicoes.append(exists().where(and_(*da_entrega)))
    return condicoes


def _entregas_de(conexao, ids: List[str]) -> Dict[str, List[Entrega]]:
    """Entregas de várias notificações numa consulta só, agrupadas pela notificação."""
    agrupadas: Dict[str, List[Entrega]] = {}
    if not ids:
        return agrupadas
    consulta = select(entregas).where(entregas.c.notificacao_id.in_(ids)).order_by(entregas.c.seq)
    for linha in conexao.execute(consulta):
        agrupadas.setdefault(linha.notificacao_id, []).append(_para_entrega(linha))
    return agrupadas


def _para_notificacao(linha) -> Notificacao:
    return Notificacao(id=linha.id, api_key=linha.api_key_prefixo, canal=linha.canal, destino=linha.destino,
                       conteudo=linha.conteudo, tipo=linha.tipo, status=StatusNotificacao(linha.status),
                       aplicacao_id=linha.aplicacao_id, criada_em=linha.criada_em)


def _para_entrega(linha) -> Entrega:
    return Entrega(id=linha.id, notificacao_id=linha.notificacao_id, rota=Rota(linha.canal, linha.destino),
                   estado=EstadoEntrega(linha.estado), tentativas=linha.tentativas,
                   atualizada_em=_instante(linha.atualizada_em), ultimo_erro=linha.ultimo_erro,
                   proxima_tentativa_em=_instante(linha.proxima_tentativa_em))
