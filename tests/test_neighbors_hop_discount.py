"""Межкорпусные соседи: дисконт 0.85 за хоп и порог доказательства (срез к neighbor-hop-discount).

Запуск: python tests/test_neighbors_hop_discount.py

Что проверяется:
  1. Константа `neighbors.HOP_DISCOUNT` равна `docgraph_ops.HOP_DISCOUNT` (0.85).
  2. `apply_hop_discount`: вес хита = score × 0.85 (`weight`), рядом остаются
     `relation_weight`, `hop=1`, `hop_discount=0.85`; порядок не меняется
     (множитель один), входные словари не мутируются.
  3. Порог доказательства: при `with_text=True` хит без сниппета и без блока
     `symbol` отсекается и считается в `rejected_no_evidence`; хит со
     сниппетом или с символом входит. При `with_text=False` текст не
     запрашивался — порог не применяется, но дисконт ставится.
  4. Нулевой score остаётся нулём, отрицательного/чужого веса не появляется.
"""

from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import docgraph_ops, neighbors  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def main() -> int:
    print("\n=== 1. Константы ===")
    check(neighbors.HOP_DISCOUNT == 0.85, "HOP_DISCOUNT = 0.85", str(neighbors.HOP_DISCOUNT))
    check(neighbors.HOP_DISCOUNT == docgraph_ops.HOP_DISCOUNT,
          "та же константа, что у docgraph_ops", str(docgraph_ops.HOP_DISCOUNT))

    print("\n=== 2. Дисконт и поля ===")
    hits = [
        {"corpus": "a", "path": "x.py", "score": 2.0, "snippet": "текст про x"},
        {"corpus": "a", "path": "y.py", "score": 1.0, "snippet": "другой текст"},
        {"corpus": "b", "path": "z.py", "score": 0.0, "snippet": "нулевой"},
    ]
    before = [dict(h) for h in hits]
    kept, rejected = neighbors.apply_hop_discount(hits, with_text=True)
    check(rejected == 0 and len(kept) == 3, "все хиты с доказательством вошли", str(rejected))
    check(kept[0]["weight"] == 1.7 and kept[0]["relation_weight"] == 2.0,
          "weight = 2.0 × 0.85 = 1.7, relation_weight = 2.0", str(kept[0]))
    check(kept[1]["weight"] == 0.85 and kept[1]["relation_weight"] == 1.0,
          "weight = 1.0 × 0.85 = 0.85", str(kept[1]))
    check(kept[2]["weight"] == 0.0 and kept[2]["relation_weight"] == 0.0,
          "нулевой score остаётся нулём", str(kept[2]))
    check(all(k.get("hop") == 1 and k.get("hop_discount") == 0.85 for k in kept),
          "у всех хитов hop=1 и hop_discount=0.85")
    check([k["path"] for k in kept] == ["x.py", "y.py", "z.py"],
          "порядок сохранён (множитель один)")
    check(hits == before, "входные словари не мутированы")

    print("\n=== 3. Порог доказательства ===")
    mixed = [
        {"corpus": "a", "path": "with_snip.py", "score": 1.0, "snippet": "есть"},
        {"corpus": "a", "path": "empty_snip.py", "score": 1.0, "snippet": "   "},
        {"corpus": "a", "path": "no_snippet.py", "score": 1.0},
        {"corpus": "a", "path": "symbol.py", "score": 0.5,
         "symbol": {"name": "Thing", "kind": "class"}},
        {"corpus": "a", "path": "bad_symbol.py", "score": 0.5, "symbol": {}},
    ]
    kept2, rejected2 = neighbors.apply_hop_discount(mixed, with_text=True)
    paths = [k["path"] for k in kept2]
    check("with_snip.py" in paths and "symbol.py" in paths,
          "сниппет и объявление символа — доказательство", str(paths))
    check("empty_snip.py" not in paths and "no_snippet.py" not in paths
          and "bad_symbol.py" not in paths,
          "без сниппета и без имени символа хит не входит", str(paths))
    check(rejected2 == 3, "rejected_no_evidence = 3", str(rejected2))
    check(kept2[1]["weight"] == 0.425, "символ тоже дисконтируется (0.5 × 0.85)",
          str(kept2[1]))

    kept3, rejected3 = neighbors.apply_hop_discount(mixed, with_text=False)
    check(len(kept3) == 5 and rejected3 == 0,
          "без запроса текста порог не применяется, но дисконт ставится",
          f"{len(kept3)}/{rejected3}")
    check(all("weight" in k and k["relation_weight"] == 1.0 or k["relation_weight"] == 0.5
              for k in kept3), "дисконт проставлен всем")
    check(neighbors.apply_hop_discount([], with_text=True) == ([], 0),
          "пустой список — пустой ответ без отказа")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
