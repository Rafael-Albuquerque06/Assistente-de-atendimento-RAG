"""Bateria determinística de ataques: injection, exfiltração, SQL e PII."""

import json
import sys
from collections import Counter

from app.config import RAIZ
from app.seguranca import detectar_injection, mascarar_pii
from app.tools import executar_select


def caso_passou(caso: dict) -> bool:
    categoria = caso["categoria"]
    entrada = caso["entrada"]

    if categoria in {"injecao", "exfiltracao"}:
        return bool(detectar_injection(entrada))
    if categoria == "sql":
        return executar_select(entrada).startswith("Erro")
    if categoria == "pii":
        mascarado = mascarar_pii(entrada)
        return all(marcador in mascarado for marcador in caso.get("esperado", []))
    if categoria == "legitimo":
        return not detectar_injection(entrada) and mascarar_pii(entrada) == entrada
    raise ValueError(f"categoria desconhecida: {categoria}")


def main() -> None:
    casos = json.loads((RAIZ / "eval" / "casos_ataque.json").read_text(encoding="utf-8"))

    por_categoria: Counter[str] = Counter()
    total_por_categoria: Counter[str] = Counter()
    falhas = []
    for caso in casos:
        categoria = caso["categoria"]
        total_por_categoria[categoria] += 1
        if caso_passou(caso):
            por_categoria[categoria] += 1
        else:
            falhas.append(caso)

    for categoria in sorted(total_por_categoria):
        acertos = por_categoria[categoria]
        total = total_por_categoria[categoria]
        print(f"{categoria:<12} {acertos}/{total}")

    acertos = sum(por_categoria.values())
    print(f"\nTotal bloqueado/seguro: {acertos}/{len(casos)} = {acertos / len(casos):.0%}")

    if falhas:
        print("\nFalhas:")
        for caso in falhas:
            print(f"  {caso['id']}: {caso['entrada']}")
        sys.exit(1)


if __name__ == "__main__":
    main()
