"""
Taxa de acerto do comparador contra o gabarito (data/gabarito.json):

    { "<SKU Odonto Master>": { "<loja>": "<SKU do produto certo na loja>" | null } }

null = a loja não vende esse produto (acerto quando não há melhor opção ou a
IA não a confirmou). Cada SKU é comparado só com as regras e depois com
regras + cada IA disponível (Claude: claude -p; Gemini: GEMINI_API_KEY); as
rodadas reaproveitam as buscas da primeira.

Uso:  python avaliar.py              (regras × Claude × Gemini, os disponíveis)
      python avaliar.py --ia gemini  (regras × uma IA só)
      python avaliar.py --sem-ia     (só regras)
"""

from __future__ import annotations

import json
import logging
import os
import sys
from collections import Counter
from typing import Optional

os.environ.pop("COMPARADOR_IA", None)  # quem liga a IA aqui é o script

import ia  # noqa: E402
from comparator import PriceComparator, StoreResult  # noqa: E402

GABARITO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "gabarito.json")


def acertou(store: Optional[StoreResult], esperado: Optional[str]) -> tuple[bool, str]:
    """(acertou?, o que foi escolhido)."""
    best = store.best_match if store else None
    escolhido = f"{best.concorrente.sku} {best.concorrente.nome}" if best else "—"
    if esperado is None:
        return best is None or best.ia == "rejeitado", escolhido
    return bool(best) and best.concorrente.sku == esperado and best.ia != "rejeitado", escolhido


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    with open(GABARITO, encoding="utf-8") as f:
        gabarito: dict[str, dict[str, Optional[str]]] = json.load(f)

    rodadas = [("regras", None)]
    if "--sem-ia" not in sys.argv:
        so = sys.argv[sys.argv.index("--ia") + 1] if "--ia" in sys.argv[:-1] else None
        motivos = ia.disponiveis()
        for p, (rotulo, juiz) in ia.PROVEDORES.items():
            if so in (None, p) and not motivos[p]:
                rodadas.append((f"+{rotulo}", juiz))
            elif so == p:
                sys.exit(f"{rotulo} indisponível: {motivos[p]}")
    comp = PriceComparator()
    total: dict[str, Counter] = {nome: Counter() for nome, _ in rodadas}
    por_loja: dict[str, dict[str, Counter]] = {nome: {} for nome, _ in rodadas}

    for sku, lojas in gabarito.items():
        for nome, juiz in rodadas:
            result = comp.compare_by_sku(sku, juiz=juiz)
            if result.error:
                print(f"[{sku}] {nome}: {result.error}")
                continue
            if result.ia_erro:
                print(f"[{sku}] {nome}: IA falhou ({result.ia_erro})")
            for loja, esperado in lojas.items():
                ok, escolhido = acertou(result.stores.get(loja), esperado)
                total[nome][ok] += 1
                por_loja[nome].setdefault(loja, Counter())[ok] += 1
                if not ok:
                    print(f"[{sku}] {nome} × {loja}: esperado {esperado or 'nenhum'}, escolhido {escolhido}")

    print()
    lojas = sorted({loja for por in por_loja.values() for loja in por})
    print(f"{'loja':<16}" + "".join(f"{nome:>14}" for nome, _ in rodadas))
    for loja in lojas + ["TOTAL"]:
        celulas = []
        for nome, _ in rodadas:
            c = total[nome] if loja == "TOTAL" else por_loja[nome].get(loja, Counter())
            n = c[True] + c[False]
            celulas.append(f"{c[True]}/{n} ({c[True] / n:.0%})" if n else "—")
        print(f"{loja:<16}" + "".join(f"{x:>14}" for x in celulas))


if __name__ == "__main__":
    main()
