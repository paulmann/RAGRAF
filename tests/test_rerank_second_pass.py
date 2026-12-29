"""Второй проход реранка не подключён: отрицательное решение зафиксировано."""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf import rerank  # noqa: E402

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
    print("=" * 70)
    print("RERANK-SECOND-PASS: ОТРИЦАТЕЛЬНОЕ РЕШЕНИЕ")
    print("=" * 70)
    lexvec = (REPO / "src" / "ragraf" / "lexvec.py").read_text(encoding="utf-8")
    facade = (REPO / "src" / "ragraf" / "facade.py").read_text(encoding="utf-8")
    check("feature_rerank" not in lexvec and "from .rerank" not in lexvec,
          "feature_rerank не вызывается из lexvec.py")
    check("feature_rerank" not in facade and "from .rerank" not in facade,
          "feature_rerank не вызывается из facade.py")
    settings = (REPO / "src" / "ragraf" / "settings.py").read_text(encoding="utf-8")
    check("search_rerank" not in settings,
          "настройка search_rerank не заведена (disproved)")
    hits = [
        {"chunk_id": "a", "path": "src/foo.py", "score": 0.9,
         "why": "rrf"},
        {"chunk_id": "b", "path": "src/bar.py", "score": 0.8,
         "why": "rrf"},
    ]
    texts = {"a": "def foo(): return 1", "b": "def bar(): return 2"}
    original = [dict(h) for h in hits]
    ranked = rerank.feature_rerank(hits, texts, "foo")
    check(hits == original, "feature_rerank не мутирует исходные хиты")
    check(len(ranked) == 2 and ranked[0]["chunk_id"] == "a",
          "feature_rerank остаётся доступным как замерный модуль")
    check("rerank" not in (REPO / "src" / "ragraf" / "lexvec.py").read_text(
        encoding="utf-8").split("def search_hybrid", 1)[-1][:4000].split(
            "def ", 1)[0],
        "search_hybrid не вызывает rerank")
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
