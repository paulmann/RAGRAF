"""Провенанс и структура документа в op_doc_search (doclayout-provenance-bench).

Запуск: python tests/test_doc_structure_provenance.py

Что проверяется:
  1. `probe_provenance`: locator `путь:start-end` разрешается в путь,
     строки, heading_chain, level, extraction_status, version_id, reader.
  2. `probe_provenance` не падает на locator без строк и без пути.
  3. `load_questions`: 6 вопросов bench/eval_docs.yaml, у каждого пути и
     фразы-свидетельства.
  4. `measure` на песочном фасаде: recall@k и Evidence@k считаются по
     сниппетам, провенанс суммируется, пустой ответ не роняет замер.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location(
    "measure_doc_structure", str(REPO / "tools" / "measure_doc_structure.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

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


class FakeFacade:
    def __init__(self, hits: list[dict]):
        self._hits = hits

    def current_rev(self) -> str:
        return "rev-test"

    def op_doc_search(self, query: str, limit: int = 5, **kw) -> dict:
        return {"found": bool(self._hits),
                "result": {"hits": list(self._hits)[:limit]}}


def main() -> int:
    print("\n=== 1. probe_provenance: полный хит ===")
    hit = {
        "locator": "docs/03_implementation/PASSAGE-OUTLINE.md:93-106",
        "path": "docs/03_implementation/PASSAGE-OUTLINE.md",
        "kind": "section", "extraction_status": "ok",
        "structure": {"heading_chain": ["Пассаж", "Пределы"], "level": 2,
                      "importance": 0.85},
        "provenance": {"reader": "text"},
        "version_id": "c565d940",
    }
    p = M.probe_provenance(hit)
    check(p["locator_resolves"], "locator разрешается в путь")
    check(p["has_lines"], "строки в locator есть")
    check(p["has_heading_chain"] and p["has_structure_level"],
          "heading_chain и level есть")
    check(p["extraction_ok"] and p["version_id"], "extraction_ok и version_id")
    check(p["importance"] == 0.85, "importance сохранён")

    print("\n=== 2. probe_provenance: без строк, без пути ===")
    bare = M.probe_provenance({"locator": "bench/eval_docs.yaml#/questions/0",
                               "path": "bench/eval_docs.yaml", "kind": "record",
                               "extraction_status": "ok", "version_id": "x"})
    check(bare["locator_resolves"], "locator-фрагмент (#/) разрешается")
    check(not bare["has_lines"], "без строк has_lines=False")
    check(not bare["has_heading_chain"], "без структуры heading_chain=False")
    nothing = M.probe_provenance({})
    check(not nothing["locator_resolves"] and not nothing["has_path"],
          "пустой хит не роняет probe")

    print("\n=== 3. load_questions: bench/eval_docs.yaml ===")
    qs = M.load_questions(str(REPO / "bench" / "eval_docs.yaml"))
    check(len(qs) == 6, "6 документных вопросов", str(len(qs)))
    check(all(q["question"] and q["expect_paths"] and q["expect_evidence"]
              for q in qs), "у всех есть вопрос, пути и свидетельства")

    print("\n=== 4. measure на песочном фасаде ===")
    q = {"id": "q1", "question": "где важность пассажа",
         "expect_paths": ["docs/PASSAGE-OUTLINE.md"],
         "expect_evidence": ["chunk_map.importance"]}
    hits = [
        {"locator": "docs/PASSAGE-OUTLINE.md:44-60",
         "path": "docs/PASSAGE-OUTLINE.md", "kind": "section",
         "extraction_status": "ok", "version_id": "v1",
         "structure": {"heading_chain": ["Пассаж", "Адрес"], "level": 2},
         "provenance": {"reader": "text"},
         "snippet": "важность хранится в chunk_map.importance пассажа"},
        {"locator": "docs/other.md:1-5", "path": "docs/other.md",
         "kind": "section", "extraction_status": "ok", "version_id": "v2",
         "structure": {"heading_chain": ["Другое"], "level": 2},
         "provenance": {"reader": "text"}, "snippet": "другой текст"},
    ]
    data = M.measure(FakeFacade(hits), [q], limit=5)
    check(data["questions"] == 1 and data["hits"] == 2, "2 хита посчитаны")
    check(data["provenance"]["locator_resolves"] == 2, "оба locator разрешены")
    check(data["headers"]["recall_at_5"] == 1.0, "recall@5 = 1.0")
    check(data["headers"]["evidence_at_5"] == 1.0, "evidence@5 = 1.0")
    empty = M.measure(FakeFacade([]), [q], limit=5)
    check(empty["hits"] == 0 and empty["headers"]["recall_at_5"] == 0.0,
          "пустой ответ — нули без деления на ноль")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
