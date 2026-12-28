"""Имя файла-документа в запросе: извлечь, вырезать из вектора, поднять документ.

Проверяется поведение, а не наличие полей:

  1. extract находит имя файла с расширением в русском/английском запросе и
     возвращает basename + запрос без имени (пути допускаются).
  2. Приманки: без имени файла — None; число «1.2», «v1.2.3» — не имя файла.
  3. matches: basename, хвост пути, регистр; «README.md.bak» — не README.md.
  4. boost умножает score только у названного файла и пересортировывает;
     число поднятых названо; why помечается «имя документа».
  5. Приманка: ошибочное имя — 0 поднятых, порядок и состав прежние (подъём не
     обнуляет выдачу).
  6. factor <= 0 — 0 поднятых; пустое имя — 0.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import docname as dn  # noqa: E402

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


def test_extract() -> None:
    res = dn.extract("что в BENCH-HARNESS.md про порог доказательства")
    check(
        res is not None
        and res["name"] == "BENCH-HARNESS.md"
        and "BENCH-HARNESS.md" not in res["without"],
        "имя файла найдено и вырезано из запроса",
        str(res),
    )
    check(
        "порог доказательства" in (res or {}).get("without", ""),
        "остальной запрос сохранён",
        str(res),
    )

    res2 = dn.extract("покажи src/ragraf/facade.py:12040")
    check(
        res2 is not None and res2["name"] == "facade.py" and res2["raw"].endswith("facade.py"),
        "путь допускается, basename — имя",
        str(res2),
    )
    res3 = dn.extract("см. docs/03_implementation/BENCH-HARNESS.md")
    check(
        res3 is not None and res3["name"] == "BENCH-HARNESS.md",
        "путь с каталогами — basename в name",
        str(res3),
    )
    res4 = dn.extract("где описано свойство manifest.toml")
    check(res4 is not None and res4["name"] == "manifest.toml", "имя в середине фразы", str(res4))


def test_extract_traps() -> None:
    check(
        dn.extract("политика разряда и проверка лицензии") is None,
        "приманка: без имени файла — None",
    )
    check(dn.extract("версия 1.2 выпуска") is None, "приманка: число 1.2 — не имя файла")
    check(dn.extract("v1.2.3") is None, "приманка: v1.2.3 — не имя файла")
    check(dn.extract("") is None and dn.extract(None) is None, "пустой запрос и None — None")
    only = dn.extract("README.md")
    check(
        only is not None and only["name"] == "README.md" and only["without"] == "",
        "запрос только из имени — without пуст",
        str(only),
    )


def test_matches() -> None:
    check(dn.matches("docs/README.md", "README.md"), "basename в подкаталоге — совпадение")
    check(dn.matches("src/ragraf/facade.py", "FACADE.PY"), "регистр не важен")
    check(dn.matches("a/b/c/manifest.toml", "b/c/manifest.toml"), "хвост пути — совпадение")
    check(
        not dn.matches("docs/README.md.bak", "README.md"), "приманка: README.md.bak — не README.md"
    )
    check(not dn.matches("docs/READMExmd", "README.md"), "приманка: другое имя — не совпадение")
    check(not dn.matches("", "README.md") and not dn.matches("a.md", ""), "пустые значения — False")


def _items() -> list[dict]:
    return [
        {"path": "src/other.py", "score": 100.0, "why": "совпало по: лексика"},
        {"path": "docs/BENCH-HARNESS.md", "score": 80.0, "why": "совпало по: вектор"},
        {"path": "tools/BENCH-HARNESS.md", "score": 70.0, "why": "совпало по: лексика"},
    ]


def test_boost() -> None:
    items = _items()
    raised = dn.boost(items, "BENCH-HARNESS.md")
    check(
        raised == 2 and items[0]["path"].endswith("BENCH-HARNESS.md"),
        "названный документ поднят наверх",
        str([(i["path"], i["score"]) for i in items]),
    )
    check(
        abs(items[0]["score"] - 120.0) < 1e-6
        and abs(items[1]["score"] - 105.0) < 1e-6
        and abs(items[2]["score"] - 100.0) < 1e-6,
        "score умножен на 1.5 только у названного файла",
        str([(i["path"], i["score"]) for i in items]),
    )
    check(
        items[2]["path"] == "src/other.py" and items[2]["score"] == 100.0,
        "чужой хит не тронут по величине",
    )
    check("имя документа" in items[0]["why"], "why помечен причиной буста", items[0]["why"])
    bare = dn.boost(_items(), "BENCH-HARNESS.md", factor=1.0)
    check(bare == 2, "factor=1.0 — считает совпадения, score не меняет")


def test_boost_traps() -> None:
    items = _items()
    before = [(i["path"], i["score"]) for i in items]
    raised = dn.boost(items, "нет-такого.md")
    after = [(i["path"], i["score"]) for i in items]
    check(
        raised == 0 and before == after and len(items) == 3,
        "приманка: ошибочное имя — 0 поднятых, выдача не обнулена и не переставлена",
        f"{raised} {before} {after}",
    )
    check(dn.boost(_items(), "BENCH-HARNESS.md", factor=0) == 0, "factor=0 — буста нет")
    check(dn.boost([], "BENCH-HARNESS.md") == 0, "пустая выдача — 0")


def main() -> int:
    print("=" * 70)
    print("ИМЯ ДОКУМЕНТА В ЗАПРОСЕ: ВЫРЕЗАТЬ ИЗ ВЕКТОРА И ПОДНЯТЬ БЕЗ ФИЛЬТРА")
    print("=" * 70)
    for fn in (test_extract, test_extract_traps, test_matches, test_boost, test_boost_traps):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
