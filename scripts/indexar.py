"""Cria o índice vetorial das políticas."""

import argparse

from app.config import DIR_CHROMA
from app.rag import indexar_politicas, indice_existe


def main() -> None:
    parser = argparse.ArgumentParser(description="Indexa as políticas no Chroma.")
    parser.add_argument(
        "--if-missing", action="store_true", help="não faz nada se já houver índice"
    )
    parser.add_argument("--forcar", action="store_true", help="apaga e recria o índice")
    args = parser.parse_args()

    if args.if_missing and indice_existe():
        print(f"Índice já existe em {DIR_CHROMA}")
        return

    try:
        quantidade = indexar_politicas(forcar=args.forcar)
    except RuntimeError as exc:
        print(f"Erro: {exc}")
        raise SystemExit(1) from exc

    if quantidade:
        print(f"{quantidade} chunks indexados em {DIR_CHROMA}")
    else:
        print(f"Índice já existe em {DIR_CHROMA}. Use --forcar para recriar.")


if __name__ == "__main__":
    main()
