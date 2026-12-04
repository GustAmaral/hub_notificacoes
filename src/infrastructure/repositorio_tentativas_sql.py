"""Repositório de tentativas em banco relacional (SQLAlchemy Core).

Mesmo contrato do repositório em memória: o caso de uso e as consultas não
sabem qual implementação estão usando. O histórico sobrevive a reinícios e
deploys (RNF02, RNF05). Tentativa gravada não é alterada nem apagada (RN07):
por isso não há `limpar` aqui, ao contrário do repositório em memória.
"""

from __future__ import annotations

from typing import List

from sqlalchemy import Engine, func, insert, select

from src.domain.entidades import StatusTentativa, Tentativa
from src.infrastructure.banco import tentativas
from src.infrastructure.repositorio_tentativas import RepositorioTentativas


class RepositorioTentativasSql(RepositorioTentativas):
    """Tentativas guardadas na tabela `tentativas`, na ordem em que foram gravadas."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def salvar(self, tentativa: Tentativa) -> None:
        with self._engine.begin() as conexao:
            conexao.execute(insert(tentativas).values(
                id=tentativa.id,
                canal=tentativa.canal,
                destino=tentativa.destino,
                status=tentativa.status.value,
                latencia_ms=tentativa.latencia_ms,
                erro=tentativa.erro,
                timestamp=tentativa.timestamp,
                entrega_id=tentativa.entrega_id,
            ))

    def listar(self) -> List[Tentativa]:
        consulta = select(tentativas).order_by(tentativas.c.seq)
        with self._engine.connect() as conexao:
            return [_para_tentativa(linha) for linha in conexao.execute(consulta)]

    def da_entrega(self, entrega_id: str) -> List[Tentativa]:
        consulta = select(tentativas).where(tentativas.c.entrega_id == entrega_id).order_by(tentativas.c.seq)
        with self._engine.connect() as conexao:
            return [_para_tentativa(linha) for linha in conexao.execute(consulta)]

    def contar_por_canal(self, canal: str) -> int:
        return self._contar(tentativas.c.canal == canal)

    def contar_por_status(self, status: StatusTentativa) -> int:
        return self._contar(tentativas.c.status == StatusTentativa(status).value)

    def _contar(self, condicao) -> int:
        with self._engine.connect() as conexao:
            return conexao.execute(select(func.count()).select_from(tentativas).where(condicao)).scalar_one()


def _para_tentativa(linha) -> Tentativa:
    return Tentativa(
        id=linha.id,
        canal=linha.canal,
        destino=linha.destino,
        status=StatusTentativa(linha.status),
        latencia_ms=linha.latencia_ms,
        erro=linha.erro,
        timestamp=linha.timestamp,
        entrega_id=linha.entrega_id,
    )
