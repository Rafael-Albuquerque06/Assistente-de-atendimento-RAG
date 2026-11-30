"""Classifica em lote as interações gravadas e atualiza a tabela."""

import argparse
import logging

from app.classificador import Ticket, criar_classificador
from app.config import CAMINHO_BANCO
from app.db import conectar

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description="Classifica interações pendentes.")
    parser.add_argument("--limite", type=int, default=50)
    args = parser.parse_args()

    con = conectar(CAMINHO_BANCO)
    try:
        linhas = con.execute(
            """
            SELECT id, mensagem
            FROM interacoes
            WHERE intencao IS NULL
            ORDER BY id
            LIMIT ?
            """,
            (args.limite,),
        ).fetchall()
        if not linhas:
            print("Nenhuma interação pendente.")
            return

        classificador = criar_classificador()
        resultados = classificador.batch(
            [{"mensagem": linha["mensagem"]} for linha in linhas],
            config={"max_concurrency": 2},
            return_exceptions=True,
        )

        atualizadas = 0
        for linha, resultado in zip(linhas, resultados, strict=True):
            if isinstance(resultado, Exception) or not isinstance(resultado, Ticket):
                logger.warning("falha ao classificar interacao=%s", linha["id"])
                continue
            con.execute(
                """
                UPDATE interacoes
                SET intencao = ?, urgencia = ?, sentimento = ?, resumo = ?, pedido_id = ?
                WHERE id = ?
                """,
                (
                    resultado.intencao,
                    resultado.urgencia,
                    resultado.sentimento,
                    resultado.resumo,
                    resultado.pedido_id,
                    linha["id"],
                ),
            )
            atualizadas += 1
        con.commit()
        print(f"{atualizadas}/{len(linhas)} interações classificadas.")
    finally:
        con.close()


if __name__ == "__main__":
    main()
