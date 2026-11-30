"""Mede o hit rate do retrieval: o chunk certo apareceu no top-k?"""

import argparse
import json

from app.config import RAIZ
from app.rag import buscar


def main() -> None:
    parser = argparse.ArgumentParser(description="Avalia o retrieval do RAG.")
    parser.add_argument("--k", type=int, default=4, help="quantidade de chunks recuperados")
    args = parser.parse_args()

    caminho = RAIZ / "eval" / "casos_retrieval.json"
    casos = json.loads(caminho.read_text(encoding="utf-8"))

    acertos = 0
    for caso in casos:
        documentos = buscar(caso["pergunta"], k=args.k)
        achou = any(
            doc.metadata.get("fonte") == caso["fonte"]
            and caso["secao"].casefold() in doc.metadata.get("secao", "").casefold()
            for doc in documentos
        )
        acertos += int(achou)
        if not achou:
            secoes = [f"{d.metadata.get('fonte')} §{d.metadata.get('secao')}" for d in documentos]
            print(f"ERRO  {caso['pergunta']}")
            print(f"      esperado: {caso['fonte']} §{caso['secao']}")
            print(f"      veio:     {secoes}")

    total = len(casos)
    print(f"\nHit rate@{args.k}: {acertos}/{total} = {acertos / total:.0%}")


if __name__ == "__main__":
    main()
