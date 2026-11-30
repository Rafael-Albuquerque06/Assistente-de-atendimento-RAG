"""Compara o hit rate com três tamanhos de chunk.

Gera eval/resultados_chunks.md para eu colar os números no README.
"""

import argparse
import json
import tempfile

from langchain_chroma import Chroma

from app.config import DIR_POLITICAS, RAIZ
from app.rag import criar_embeddings, dividir_documentos


def avaliar(documentos, casos, k=4) -> int:
    with tempfile.TemporaryDirectory() as pasta:
        banco = Chroma.from_documents(
            documents=documentos,
            embedding=criar_embeddings(),
            collection_name="experimento",
            persist_directory=pasta,
        )
        acertos = 0
        for caso in casos:
            recuperados = banco.similarity_search(caso["pergunta"], k=k)
            acertos += int(
                any(
                    doc.metadata.get("fonte") == caso["fonte"]
                    and caso["secao"].casefold() in doc.metadata.get("secao", "").casefold()
                    for doc in recuperados
                )
            )
        return acertos


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara tamanhos de chunk.")
    parser.add_argument("--k", type=int, default=4)
    args = parser.parse_args()

    casos = json.loads((RAIZ / "eval" / "casos_retrieval.json").read_text(encoding="utf-8"))
    linhas = ["| chunk_size | chunks | hit rate |", "|---|---|---|"]

    for tamanho in (400, 800, 1200):
        documentos = []
        for arquivo in sorted(DIR_POLITICAS.glob("*.md")):
            documentos.extend(
                dividir_documentos(
                    arquivo.read_text(encoding="utf-8"),
                    arquivo.stem,
                    tamanho=tamanho,
                )
            )
        acertos = avaliar(documentos, casos, k=args.k)
        taxa = acertos / len(casos)
        print(f"chunk={tamanho:<5} chunks={len(documentos):<3} hit rate@{args.k}={taxa:.0%}")
        linhas.append(f"| {tamanho} | {len(documentos)} | {taxa:.0%} |")

    saida = RAIZ / "eval" / "resultados_chunks.md"
    saida.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print(f"\nResultado salvo em {saida}")


if __name__ == "__main__":
    main()
