"""Mede a acurácia do classificador em 30 mensagens rotuladas por mim."""

import json
from collections import Counter

from app.classificador import Ticket, criar_classificador
from app.config import RAIZ

CAMPOS = ("intencao", "urgencia", "sentimento")


def main() -> None:
    casos = json.loads((RAIZ / "eval" / "casos_classificacao.json").read_text(encoding="utf-8"))
    classificador = criar_classificador()

    entradas = [{"mensagem": caso["mensagem"]} for caso in casos]
    resultados = classificador.batch(
        entradas,
        config={"max_concurrency": 2},
        return_exceptions=True,
    )

    acertos = Counter()
    erros: list[tuple[int, str, str, str]] = []
    for indice, (caso, resultado) in enumerate(zip(casos, resultados, strict=True)):
        if isinstance(resultado, Exception) or not isinstance(resultado, Ticket):
            erros.append((indice, caso["mensagem"], "erro", str(resultado)))
            continue
        for campo in CAMPOS:
            esperado = caso[campo]
            obtido = getattr(resultado, campo)
            if obtido == esperado:
                acertos[campo] += 1
            else:
                erros.append((indice, caso["mensagem"], campo, f"{esperado} -> {obtido}"))

    total = len(casos)
    for campo in CAMPOS:
        print(f"{campo:<12} {acertos[campo]}/{total} = {acertos[campo] / total:.0%}")

    if erros:
        print("\nErros:")
        for indice, mensagem, campo, detalhe in erros:
            print(f"  #{indice:<2} {campo:<12} {detalhe}")
            print(f"      {mensagem}")


if __name__ == "__main__":
    main()
