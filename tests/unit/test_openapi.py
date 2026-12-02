"""Testes do contrato publicado em /openapi.json (RNF06, #60).

O POST /notificacoes deve documentar todas as respostas do contrato em
docs/API.md, e toda referência de schema precisa existir no documento.
"""

from src.api.main import criar_app


def _openapi():
    return criar_app().openapi()


def _respostas_do_envio():
    return _openapi()["paths"]["/notificacoes"]["post"]["responses"]


def test_rf01_post_notificacoes_documenta_todas_as_respostas():
    assert {"202", "400", "401", "403", "422", "429"} <= set(_respostas_do_envio())


def test_rnf06_respostas_de_erro_tem_descricao_e_schema():
    for codigo in ("400", "401", "403", "422", "429"):
        resposta = _respostas_do_envio()[codigo]
        assert resposta["description"]
        assert resposta["content"]["application/json"]["schema"]


def test_rnf06_referencias_de_schema_existem():
    documento = _openapi()
    schemas = documento["components"]["schemas"]
    texto = str(documento["paths"])
    for nome in ("ErroResponse", "HTTPValidationError", "NotificacaoResponse"):
        assert f"#/components/schemas/{nome}" in texto
        assert nome in schemas
