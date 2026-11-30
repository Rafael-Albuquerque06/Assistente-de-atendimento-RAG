import sqlite3

import pytest

from app.db import conectar
from app.tools import executar_select, validar_sql
from scripts.seed import popular


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "delete from pedidos",
        "update pedidos set status = 'entregue'",
        "insert into pedidos (id) values (99)",
        "drop table pedidos",
        "select * from clientes",
        "select * from sqlite_master",
        "select * from pedidos; drop table pedidos",
        "select * from pedidos -- comentario",
        "select * from pedidos /* comentario */",
        "pragma table_info(pedidos)",
        "attach database '/tmp/outro.db' as outro",
        "select * from pedidos where produto like '%drop%'",
    ],
)
def test_rejeita_consultas_perigosas(sql):
    assert (validar_sql(sql) or "").startswith("Erro")


def test_select_valido(banco):
    saida = executar_select("select id, status from pedidos order by id", banco)
    linhas = saida.splitlines()
    assert linhas[0] == "id | status"
    assert len(linhas) == 7


def test_ponto_e_virgula_no_final_e_aceito(banco):
    saida = executar_select("select count(*) as total from pedidos;", banco)
    assert saida.startswith("total")


def test_sem_resultado(banco):
    assert executar_select("select * from pedidos where id = 999999", banco) == "Nenhum resultado."


def test_limite_de_vinte_linhas(tmp_path):
    caminho = tmp_path / "grande.db"
    popular(caminho, n_clientes=3, n_pedidos=25, sobrescrever=True)

    saida = executar_select("select id from pedidos order by id", caminho)
    assert len(saida.splitlines()) == 21


def test_join_por_virgula_e_barrado_pelo_autorizador(banco):
    saida = executar_select("select * from pedidos, clientes", banco)
    assert saida.startswith("Erro SQL")


def test_agregacoes_funcionam(banco):
    saida = executar_select(
        "select status, count(*) as total from pedidos group by status order by total desc",
        banco,
    )
    assert saida.startswith("status | total")
    assert "entregue" in saida


def test_conexao_somente_leitura_recusa_escrita(banco):
    con = conectar(banco, somente_leitura=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("insert into pedidos (id) values (999)")
    finally:
        con.close()
