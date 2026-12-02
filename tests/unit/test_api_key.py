"""Testes da entidade ApiKey e do repositório de chaves (#71).

Rastreabilidade: RF11 (gerar API Keys), RNF03 (chave em claro nunca
guardada) e RN06 (revogação irreversível).
"""

import dataclasses
import logging
from datetime import datetime, timedelta, timezone

import pytest

from src.domain.api_key import (
    PREFIXO,
    ApiKey,
    ChaveRevogadaErro,
    PoliticaDaChave,
    hash_da_chave,
)
from src.infrastructure.repositorio_api_keys import RepositorioApiKeysEmMemoria

AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
POLITICA = PoliticaDaChave.criar(["discord", "email"])


def _gerar(politica=POLITICA, aplicacao_id="app-1", agora=AGORA):
    return ApiKey.gerar(aplicacao_id, politica, agora)


class TestGeracao:
    def test_rnf03_chave_tem_prefixo_e_so_o_hash_e_o_prefixo_ficam_guardados(self):
        gerada = _gerar()
        chave, api_key = gerada.chave_em_claro, gerada.api_key

        assert chave.startswith(PREFIXO) and len(chave) > len(PREFIXO) + 40
        assert api_key.prefixo == chave[: len(PREFIXO) + 8]
        assert api_key.hash == hash_da_chave(chave) and api_key.hash != chave
        assert all(chave not in str(valor) for valor in dataclasses.asdict(api_key).values())

    def test_rnf03_cada_geracao_produz_chave_diferente(self):
        assert _gerar().chave_em_claro != _gerar().chave_em_claro

    def test_rnf03_repr_nao_mostra_a_chave_nem_o_hash(self):
        gerada = _gerar()
        for texto in (repr(gerada), repr(gerada.api_key)):
            assert gerada.chave_em_claro not in texto
            assert gerada.api_key.hash not in texto
        assert gerada.api_key.prefixo in repr(gerada.api_key)

    def test_rnf03_confere_so_a_propria_chave(self):
        gerada = _gerar()
        assert gerada.api_key.confere(gerada.chave_em_claro) is True
        assert gerada.api_key.confere(_gerar().chave_em_claro) is False
        assert gerada.api_key.confere("") is False

    def test_rnf03_precisa_de_aplicacao(self):
        with pytest.raises(ValueError, match="aplicação"):
            ApiKey.gerar("  ", POLITICA, AGORA)

    def test_rnf03_nada_e_logado_ao_gerar(self, caplog):
        with caplog.at_level(logging.DEBUG):
            gerada = _gerar()
        assert gerada.chave_em_claro not in caplog.text


class TestPolitica:
    def test_rf11_normaliza_canais_e_usa_limite_padrao(self):
        politica = PoliticaDaChave.criar([" Discord ", "EMAIL", "discord"])
        assert politica.canais == frozenset({"discord", "email"})
        assert politica.limite_por_minuto == 60 and politica.expira_em is None

    @pytest.mark.parametrize(
        ("canais", "limite", "expira_em", "motivo"),
        [
            ([], 60, None, "pelo menos um canal"),
            (["whatsapp"], 60, None, "Canal não suportado"),
            (["email"], 0, None, "maior que zero"),
            (["email"], True, None, "maior que zero"),
            (["email"], 1.5, None, "maior que zero"),
            (["email"], 60, datetime(2027, 1, 1), "fuso"),
        ],
    )
    def test_rf11_valores_invalidos_sao_recusados(self, canais, limite, expira_em, motivo):
        with pytest.raises(ValueError, match=motivo):
            PoliticaDaChave.criar(canais, limite, expira_em)

    def test_rf11_permite_so_os_canais_da_politica(self):
        api_key = _gerar(PoliticaDaChave.criar(["email"])).api_key
        assert api_key.permite_canal("email") and api_key.permite_canal(" EMAIL ")
        assert not api_key.permite_canal("discord")


class TestValidadeERevogacao:
    def test_rn06_chave_nova_esta_ativa(self):
        api_key = _gerar().api_key
        assert api_key.status(AGORA) == "ativa" and api_key.pode_autenticar(AGORA)

    def test_rn06_expira_no_instante_marcado(self):
        politica = PoliticaDaChave.criar(["email"], expira_em=AGORA + timedelta(days=1))
        api_key = _gerar(politica).api_key
        assert api_key.status(AGORA + timedelta(days=1) - timedelta(seconds=1)) == "ativa"
        assert api_key.status(AGORA + timedelta(days=1)) == "expirada"
        assert not api_key.pode_autenticar(AGORA + timedelta(days=2))

    def test_rn06_revogada_nao_autentica_e_tem_prioridade_sobre_expirada(self):
        politica = PoliticaDaChave.criar(["email"], expira_em=AGORA + timedelta(days=1))
        revogada = _gerar(politica).api_key.revogar(AGORA)
        assert revogada.revogada and revogada.revogada_em == AGORA
        assert revogada.status(AGORA + timedelta(days=5)) == "revogada"
        assert not revogada.pode_autenticar(AGORA)

    def test_rn06_revogar_de_novo_mantem_a_primeira_data(self):
        revogada = _gerar().api_key.revogar(AGORA)
        assert revogada.revogar(AGORA + timedelta(hours=1)).revogada_em == AGORA

    def test_rn06_nao_existe_operacao_para_reativar(self):
        api_key = _gerar().api_key
        assert not any(hasattr(api_key, nome) for nome in ("reativar", "ativar", "desrevogar"))

    def test_rn06_registrar_uso_anota_o_horario_e_e_proibido_em_revogada(self):
        api_key = _gerar().api_key
        usada = api_key.registrar_uso(AGORA + timedelta(minutes=5))
        assert usada.ultimo_uso == AGORA + timedelta(minutes=5) and api_key.ultimo_uso is None
        with pytest.raises(ChaveRevogadaErro):
            api_key.revogar(AGORA).registrar_uso(AGORA)


class TestRepositorio:
    def test_rn06_busca_por_hash_e_por_id(self):
        repositorio = RepositorioApiKeysEmMemoria()
        gerada = _gerar()
        repositorio.salvar(gerada.api_key)

        assert repositorio.buscar_por_hash(hash_da_chave(gerada.chave_em_claro)) == gerada.api_key
        assert repositorio.buscar_por_hash(hash_da_chave("hub_live_outra")) is None
        assert repositorio.buscar_por_id(gerada.api_key.id) == gerada.api_key

    def test_rn06_lista_da_mais_nova_para_a_mais_antiga_e_por_aplicacao(self):
        repositorio = RepositorioApiKeysEmMemoria()
        antiga = _gerar(aplicacao_id="loja", agora=AGORA).api_key
        nova = _gerar(aplicacao_id="loja", agora=AGORA + timedelta(hours=1)).api_key
        outra = _gerar(aplicacao_id="blog", agora=AGORA + timedelta(hours=2)).api_key
        for chave in (antiga, nova, outra):
            repositorio.salvar(chave)

        assert repositorio.listar() == [outra, nova, antiga]
        assert repositorio.listar("loja") == [nova, antiga]

    def test_rn06_revogada_nao_volta_a_valer_nem_por_copia(self):
        repositorio = RepositorioApiKeysEmMemoria()
        api_key = _gerar().api_key
        repositorio.salvar(api_key.revogar(AGORA))

        with pytest.raises(ChaveRevogadaErro):
            repositorio.salvar(api_key)  # a cópia de antes da revogação
        with pytest.raises(ChaveRevogadaErro):
            repositorio.salvar(dataclasses.replace(api_key, revogada_em=AGORA + timedelta(days=1)))
        assert repositorio.buscar_por_id(api_key.id).revogada_em == AGORA

    def test_rn06_atualizar_chave_ativa_funciona(self):
        repositorio = RepositorioApiKeysEmMemoria()
        api_key = _gerar().api_key
        repositorio.salvar(api_key)
        repositorio.salvar(api_key.registrar_uso(AGORA))
        assert repositorio.buscar_por_id(api_key.id).ultimo_uso == AGORA
