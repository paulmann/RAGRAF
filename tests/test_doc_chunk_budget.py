"""Бюджет документного чанка против vector_partial: сводка и варианты бюджета.

Проверяется поведение:

  1. summarize: chunks, vector_partial (текст длиннее EMBED_MAX_CHARS),
     доля, символы, vector_chars (обрезанные до предела), максимум, by_kind.
  2. Приманка: пустой список — нули и доля 0.0, без деления на ноль.
  3. boundaries: budgets(max_tokens) выставляет всем видам максимум, сохраняет
     минимум не выше максимума; после выхода BUDGETS и DEFAULT_BUDGET прежние.
  4. Приманка: исключение внутри budgets(max_tokens) всё равно возвращает
     бюджеты (finally).
  5. compare_variants: ключи по вариантам; для пустого узла — нулевые сводки.
"""

from __future__ import annotations

import pathlib
import sys
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import docbudget as db  # noqa: E402
from ragraf import docchunk  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def test_summarize() -> None:
    chunks = [
        SimpleNamespace(text="a" * 1500, kind="section"),
        SimpleNamespace(text="b" * 5000, kind="section"),
        SimpleNamespace(text="c" * 100, kind="record"),
    ]
    s = db.summarize(chunks)
    check(
        s["chunks"] == 3 and s["vector_partial"] == 1, "chunks и vector_partial посчитаны", str(s)
    )
    check(
        abs(s["vector_partial_share"] - round(1 / 3, 6)) < 1e-6,
        "доля vector_partial = 1/3",
        str(s["vector_partial_share"]),
    )
    check(
        s["chars"] == 6600 and s["vector_chars"] == 1500 + 4000 + 100,
        "chars и vector_chars (обрезан до предела)",
        str(s),
    )
    check(s["max_chunk_chars"] == 5000, "максимум чанка назван", str(s["max_chunk_chars"]))
    check(
        s["by_kind"]["section"] == {"n": 2, "vector_partial": 1, "chars": 6500}
        and s["by_kind"]["record"]["n"] == 1,
        "разбивка по видам верна",
        str(s["by_kind"]),
    )
    check(
        db.summarize([SimpleNamespace(text="d" * 4000, kind="x")])["vector_partial"] == 0,
        "приманка: ровно 4000 символов — не partial",
    )


def test_summarize_empty() -> None:
    s = db.summarize([])
    check(
        s["chunks"] == 0
        and s["vector_partial"] == 0
        and s["vector_partial_share"] == 0.0
        and s["chars"] == 0
        and s["max_chunk_chars"] == 0,
        "приманка: пустой список — нули, не деление на ноль",
        str(s),
    )


def test_budgets_context() -> None:
    old_budgets = dict(docchunk.BUDGETS)
    old_default = docchunk.DEFAULT_BUDGET
    with db.budgets(950):
        check(
            all(v[1] == 950 for v in docchunk.BUDGETS.values())
            and docchunk.DEFAULT_BUDGET[1] == 950,
            "внутри контекста все максимумы = 950",
            str(docchunk.BUDGETS),
        )
        check(
            all(v[0] <= 950 for v in docchunk.BUDGETS.values()),
            "минимум не выше максимума",
            str(docchunk.BUDGETS),
        )
    check(
        docchunk.BUDGETS == old_budgets and docchunk.DEFAULT_BUDGET == old_default,
        "после выхода бюджеты восстановлены",
    )
    try:
        with db.budgets(800):
            raise RuntimeError("бум")
    except RuntimeError:
        pass
    check(
        docchunk.BUDGETS == old_budgets and docchunk.DEFAULT_BUDGET == old_default,
        "приманка: исключение внутри — бюджеты всё равно восстановлены",
    )


def test_compare_variants() -> None:
    result = db.compare_variants({})
    check(
        set(result) == {"1200", "950", "800"},
        "compare_variants: ключи по вариантам",
        str(list(result)),
    )
    check(
        all(item["chunks"] == 0 for item in result.values()),
        "пустой набор узлов — нулевые сводки",
        str(result),
    )
    check(
        set(db.VARIANT_MAX_TOKENS) == {1200, 950, 800} and db.EMBED_MAX_CHARS == 4000,
        "константы замера: 1200/950/800 и предел 4000",
    )


def main() -> int:
    print("=" * 70)
    print("БЮДЖЕТ ДОКУМЕНТНОГО ЧАНКА ПРОТИВ VECTOR_PARTIAL")
    print("=" * 70)
    for fn in (test_summarize, test_summarize_empty, test_budgets_context, test_compare_variants):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
