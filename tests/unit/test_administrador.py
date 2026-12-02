"""Testes do administrador, do hash de senha e da criação do primeiro administrador (#65).

Rastreabilidade: RF15 (autenticação do administrador) e RNF03 (nenhuma
credencial em texto puro).
"""

import dataclasses
import hmac
import logging

import pytest

from src.application.administradores import garantir_primeiro_administrador
from src.domain import administrador as modulo
from src.domain.administrador import Administrador, SenhaHash, credenciais_conferem
from src.infrastructure.repositorio_administradores import (
    AdministradorJaExisteErro,
    RepositorioAdministradoresEmMemoria,
)

SENHA = "senha-forte-123"


class TestSenhaHash:
    def test_rnf03_hash_nao_contem_a_senha_e_registra_os_parametros(self):
        hash_ = SenhaHash.gerar(SENHA)
        assert SENHA not in hash_.valor
        algoritmo, n, r, p, sal, derivada = hash_.valor.split("$")
        assert (algoritmo, n, r, p) == ("scrypt", str(2**14), "8", "1")
        assert sal and derivada

    def test_rnf03_mesma_senha_gera_hashes_diferentes_por_causa_do_sal(self):
        assert SenhaHash.gerar(SENHA).valor != SenhaHash.gerar(SENHA).valor

    def test_rnf03_confere_a_senha_certa_e_recusa_as_outras(self):
        hash_ = SenhaHash.gerar(SENHA)
        assert hash_.confere(SENHA) is True
        for errada in ("senha-forte-12", "SENHA-FORTE-123", "", SENHA + " "):
            assert hash_.confere(errada) is False

    def test_rnf03_compara_em_tempo_constante(self, monkeypatch):
        chamadas = []
        original = hmac.compare_digest
        monkeypatch.setattr(modulo.hmac, "compare_digest", lambda a, b: chamadas.append(1) or original(a, b))

        SenhaHash.gerar(SENHA).confere("outra-senha-qualquer")

        assert chamadas == [1]

    @pytest.mark.parametrize(
        "corrompido",
        ["", "texto-puro", "md5$1$1$1$c2Fs$aGFzaA==", "scrypt$x$8$1$c2Fs$aGFzaA==", "scrypt$1073741824$8$1$c2Fs$aGFzaA=="],
    )
    def test_rnf03_hash_corrompido_ou_de_outro_formato_nunca_autentica(self, corrompido):
        assert SenhaHash(corrompido).confere(SENHA) is False

    @pytest.mark.parametrize("curta", ["", "1234567"])
    def test_rnf03_senha_curta_e_recusada(self, curta):
        with pytest.raises(ValueError, match="pelo menos 8"):
            SenhaHash.gerar(curta)

    def test_rnf03_repr_nao_mostra_o_hash(self):
        hash_ = SenhaHash.gerar(SENHA)
        assert hash_.valor not in repr(hash_)


class TestAdministrador:
    def test_rf15_novo_normaliza_o_email_e_guarda_so_o_hash(self):
        admin = Administrador.novo("  Ana@Exemplo.COM ", SENHA)
        assert admin.email == "ana@exemplo.com"
        assert admin.confere_senha(SENHA) and not admin.confere_senha("errada-123")
        assert all(SENHA not in str(valor) for valor in dataclasses.asdict(admin).values())

    def test_rf15_repr_nao_mostra_senha_nem_hash(self):
        admin = Administrador.novo("ana@exemplo.com", SENHA)
        assert SENHA not in repr(admin)
        assert admin.senha_hash.valor not in repr(admin)
        assert "ana@exemplo.com" in repr(admin)

    def test_rf15_email_invalido_e_recusado(self):
        with pytest.raises(ValueError):
            Administrador.novo("nao-e-email", SENHA)

    def test_rf15_e_imutavel(self):
        admin = Administrador.novo("ana@exemplo.com", SENHA)
        with pytest.raises(dataclasses.FrozenInstanceError):
            admin.email = "outro@exemplo.com"

    def test_rf15_email_desconhecido_tambem_paga_o_custo_do_scrypt(self, monkeypatch):
        chamadas = []
        original = modulo._scrypt
        monkeypatch.setattr(modulo, "_scrypt", lambda *a: chamadas.append(1) or original(*a))
        modulo._hash_ficticio()  # o hash fictício é gerado uma vez; aqui medimos só a conferência
        chamadas.clear()

        assert credenciais_conferem(None, SENHA) is False
        assert chamadas == [1]

    def test_rf15_credenciais_conferem_com_administrador(self):
        admin = Administrador.novo("ana@exemplo.com", SENHA)
        assert credenciais_conferem(admin, SENHA) is True
        assert credenciais_conferem(admin, "errada-123") is False


class TestRepositorioEmMemoria:
    def test_rf15_busca_por_email_sem_diferenciar_maiusculas(self):
        repositorio = RepositorioAdministradoresEmMemoria()
        admin = Administrador.novo("ana@exemplo.com", SENHA)
        repositorio.salvar(admin)

        assert repositorio.buscar_por_email(" ANA@exemplo.com ") is admin
        assert repositorio.buscar_por_email("bia@exemplo.com") is None
        assert repositorio.contar() == 1

    def test_rf15_email_repetido_e_recusado(self):
        repositorio = RepositorioAdministradoresEmMemoria()
        repositorio.salvar(Administrador.novo("ana@exemplo.com", SENHA))
        with pytest.raises(AdministradorJaExisteErro):
            repositorio.salvar(Administrador.novo("Ana@Exemplo.com", "outra-senha-123"))


class TestPrimeiroAdministrador:
    AMBIENTE = {"ADMIN_EMAIL": "admin@exemplo.com", "ADMIN_PASSWORD": SENHA}

    def test_rf15_cria_quando_nao_ha_nenhum(self):
        repositorio = RepositorioAdministradoresEmMemoria()

        criado = garantir_primeiro_administrador(repositorio, self.AMBIENTE)

        assert criado is not None and criado.email == "admin@exemplo.com"
        assert repositorio.buscar_por_email("admin@exemplo.com").confere_senha(SENHA)

    def test_rf15_nao_cria_se_ja_existe_algum(self):
        repositorio = RepositorioAdministradoresEmMemoria()
        repositorio.salvar(Administrador.novo("ana@exemplo.com", SENHA))

        assert garantir_primeiro_administrador(repositorio, self.AMBIENTE) is None
        assert repositorio.contar() == 1
        assert repositorio.buscar_por_email("admin@exemplo.com") is None

    def test_rf15_chamar_de_novo_nao_duplica(self):
        repositorio = RepositorioAdministradoresEmMemoria()
        garantir_primeiro_administrador(repositorio, self.AMBIENTE)
        garantir_primeiro_administrador(repositorio, self.AMBIENTE)
        assert repositorio.contar() == 1

    @pytest.mark.parametrize(
        "ambiente",
        [{}, {"ADMIN_EMAIL": "admin@exemplo.com"}, {"ADMIN_PASSWORD": SENHA}, {"ADMIN_EMAIL": "  ", "ADMIN_PASSWORD": SENHA}],
    )
    def test_rf15_sem_variaveis_so_avisa(self, ambiente, caplog):
        repositorio = RepositorioAdministradoresEmMemoria()
        with caplog.at_level(logging.WARNING):
            assert garantir_primeiro_administrador(repositorio, ambiente) is None
        assert repositorio.contar() == 0
        assert "ADMIN_EMAIL e ADMIN_PASSWORD" in caplog.text

    def test_rf15_senha_curta_nao_derruba_e_nao_vai_para_o_log(self, caplog):
        repositorio = RepositorioAdministradoresEmMemoria()
        with caplog.at_level(logging.WARNING):
            assert garantir_primeiro_administrador(repositorio, {"ADMIN_EMAIL": "admin@exemplo.com", "ADMIN_PASSWORD": "abc1234"}) is None
        assert repositorio.contar() == 0
        assert "abc1234" not in caplog.text
        assert "pelo menos 8" in caplog.text

    def test_rf15_le_do_ambiente_do_processo_por_padrao(self, monkeypatch):
        monkeypatch.setenv("ADMIN_EMAIL", "env@exemplo.com")
        monkeypatch.setenv("ADMIN_PASSWORD", SENHA)
        repositorio = RepositorioAdministradoresEmMemoria()

        assert garantir_primeiro_administrador(repositorio).email == "env@exemplo.com"
