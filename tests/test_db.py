from app.db import conectar, metricas, registrar_interacao


def test_registrar_interacao_grava_sem_classificacao(banco):
    identificador = registrar_interacao("sessao-1", "meu pedido atrasou", banco)

    con = conectar(banco)
    try:
        linha = con.execute(
            "select sessao, mensagem, intencao from interacoes where id = ?",
            (identificador,),
        ).fetchone()
    finally:
        con.close()

    assert linha["sessao"] == "sessao-1"
    assert linha["mensagem"] == "meu pedido atrasou"
    assert linha["intencao"] is None


def test_metricas_agrupa_intencao_e_urgencia(banco):
    con = conectar(banco)
    try:
        con.executemany(
            """
            insert into interacoes (sessao, mensagem, intencao, urgencia, criado_em)
            values (?, ?, ?, ?, datetime('now'))
            """,
            [
                ("s1", "pedido atrasou", "entrega", "alta"),
                ("s2", "qual o prazo?", "duvida", "baixa"),
                ("s3", "outro pedido atrasou", "entrega", "alta"),
            ],
        )
        con.execute(
            """
            insert into chamados
                (protocolo, sessao, motivo, resumo, criado_em)
            values ('AUR-20261130-ABC123', 's1', 'reembolso', 'teste', datetime('now'))
            """
        )
        con.commit()
    finally:
        con.close()

    dados = metricas(banco)

    assert dados["intencoes"] == {"entrega": 2, "duvida": 1}
    assert dados["urgencias"] == {"alta": 2, "baixa": 1}
    assert dados["chamados"] == 1
