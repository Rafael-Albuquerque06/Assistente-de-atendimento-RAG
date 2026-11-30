import json
import re
from types import SimpleNamespace

import pytest
import requests

from app.db import conectar
from app.tools import abrir_chamado, buscar_endereco, consultar_cep, criar_chamado


class RespostaFalsa:
    def __init__(self, status_code=200, dados=None):
        self.status_code = status_code
        self._dados = dados or {}

    def json(self):
        return self._dados


def test_cep_valido(monkeypatch):
    monkeypatch.setattr(
        "app.tools.requests.get",
        lambda *args, **kwargs: RespostaFalsa(
            dados={
                "logradouro": "Avenida Paulista",
                "bairro": "Bela Vista",
                "localidade": "São Paulo",
                "uf": "SP",
                "ibge": "3550308",
            }
        ),
    )
    endereco = buscar_endereco("01310-100")
    assert endereco == {
        "logradouro": "Avenida Paulista",
        "bairro": "Bela Vista",
        "cidade": "São Paulo",
        "uf": "SP",
    }


def test_cep_invalido():
    assert buscar_endereco("123")["erro"] == "CEP deve ter 8 dígitos."


def test_cep_nao_encontrado(monkeypatch):
    monkeypatch.setattr(
        "app.tools.requests.get",
        lambda *args, **kwargs: RespostaFalsa(dados={"erro": True}),
    )
    assert buscar_endereco("99999999")["erro"] == "CEP não encontrado."


def test_cep_http_erro(monkeypatch):
    monkeypatch.setattr(
        "app.tools.requests.get",
        lambda *args, **kwargs: RespostaFalsa(status_code=500),
    )
    assert "HTTP 500" in buscar_endereco("01310100")["erro"]


def test_cep_timeout(monkeypatch):
    def explode(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr("app.tools.requests.get", explode)
    assert "indisponível" in buscar_endereco("01310100")["erro"]


def test_tool_cep_devolve_json(monkeypatch):
    monkeypatch.setattr(
        "app.tools.requests.get",
        lambda *args, **kwargs: RespostaFalsa(dados={"localidade": "Recife", "uf": "PE"}),
    )
    dados = json.loads(consultar_cep.invoke({"cep": "50030-230"}))
    assert dados["cidade"] == "Recife"


def test_criar_chamado_mascara_resumo(banco):
    dados = criar_chamado(
        "reembolso",
        "cliente com cpf 123.456.789-09 pediu reembolso",
        pedido_id=1,
        sessao="sessao-teste",
        caminho=banco,
    )
    assert re.fullmatch(r"AUR-\d{8}-[A-Z0-9]{6}", dados["protocolo"])

    con = conectar(banco)
    try:
        linha = con.execute(
            "select sessao, resumo, pedido_id from chamados where protocolo = ?",
            (dados["protocolo"],),
        ).fetchone()
    finally:
        con.close()

    assert linha["sessao"] == "sessao-teste"
    assert "[CPF]" in linha["resumo"]
    assert "123.456.789-09" not in linha["resumo"]
    assert linha["pedido_id"] == 1


def test_criar_chamado_com_pedido_inexistente(banco):
    with pytest.raises(ValueError, match="não encontrado"):
        criar_chamado("reclamação", "pedido sumiu", 999999, "sessao", banco)


def test_tool_abrir_chamado_recebe_sessao_do_contexto(banco):
    runtime = SimpleNamespace(config={"configurable": {"sessao": "sessao-tool"}})
    saida = abrir_chamado.func("duvida", "quero falar com alguem", runtime, None)
    assert "Chamado aberto" in saida

    con = conectar(banco)
    try:
        linha = con.execute("select sessao from chamados order by id desc limit 1").fetchone()
    finally:
        con.close()
    assert linha["sessao"] == "sessao-tool"
