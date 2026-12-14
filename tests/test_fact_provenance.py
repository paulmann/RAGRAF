"""Провенанс факта: вид источника, ссылка, автор, время; отказ без источника.

Проверяется поведение, а не наличие полей:

  1. Без вида запись помечается legacy и получает предупреждение — прежние
     вызовы не блокируются, но ответ честно говорит, что источник не назван.
  2. stated/document без source_ref — машинный отказ provenance_required
     с перечнем недостающих полей.
  3. derived не выше 0.7; «inferred» — это derived, а не четвёртый вид.
  4. Неизвестный вид — отказ со списком допустимых.
  5. system — только в служебном namespace; уверенность >= 0.8 при объявленном
     виде требует stated/document.
  6. recall возвращает провенанс: клиент отличает цитату от вывода.
  7. Миграция аддитивная: старая база без колонок открывается, строки legacy.
  8. История замены хранит провенанс заменённой версии.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys
import tempfile
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import facts as facts_mod  # noqa: E402

PASS = 0
FAIL = 0
OK = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def new_store() -> facts_mod.FactStore:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn))


def refusal(store, **kwargs) -> str:
    try:
        store.store(**kwargs)
    except facts_mod.FactError as exc:
        return exc.code
    return ""


def base(**extra):
    payload = dict(subject="тема", predicate="свойство", value="значение", now=1000.0)
    payload.update(extra)
    return payload


def test_default_legacy() -> None:
    store = new_store()
    data = store.store(**base())
    check(data["provenance"]["source_kind"] == "legacy",
          "без вида — legacy", str(data["provenance"]))
    check(any("provenance_missing" in item for item in data["warnings"]),
          "предупреждение о неназванном источнике", str(data["warnings"]))
    check(data["provenance"]["source_ref"] == "" and data["provenance"]["stated_at"] == 0.0,
          "пустые источник и время", str(data["provenance"]))


def test_required_source() -> None:
    store = new_store()
    check(refusal(store, **base(source_kind="stated")) == "provenance_required",
          "stated без ссылки — отказ")
    check(refusal(store, **base(source_kind="document", confidence=0.9)) == "provenance_required",
          "document без ссылки — отказ")
    ok = store.store(**base(source_kind="stated", source_ref="docs/TZ.md:12",
                            confidence=0.9, author="владелец"))
    check(ok["provenance"]["source_kind"] == "stated", "stated со ссылкой принят", str(ok["provenance"]))
    check(ok["provenance"]["stated_at"] == 0.0 and ok["warnings"] == [],
          "автор есть — предупреждений нет", str(ok["warnings"]))
    no_author = store.store(**base(subject="другая", source_kind="document",
                                   source_ref="README.md", confidence=0.8))
    check(any("author_missing" in item for item in no_author["warnings"]),
          "без автора — предупреждение", str(no_author["warnings"]))


def test_derived_and_alias() -> None:
    store = new_store()
    check(refusal(store, **base(source_kind="derived", confidence=0.8)) == "confidence_too_high",
          "derived с 0.8 — отказ")
    ok = store.store(**base(source_kind="derived", confidence=0.6))
    check(ok["provenance"]["source_kind"] == "derived", "derived 0.6 принят")
    alias = store.store(**base(subject="третья", source_kind="inferred", confidence=0.5))
    check(alias["provenance"]["source_kind"] == "derived",
          "inferred нормализован в derived", str(alias["provenance"]))


def test_bad_and_system() -> None:
    store = new_store()
    check(refusal(store, **base(source_kind="гадание")) == "bad_source_kind",
          "неизвестный вид — отказ")
    check(refusal(store, **base(source_kind="system", confidence=0.5)) == "bad_source_kind",
          "system в обычном namespace — отказ")
    ok = store.store(**base(namespace="system:rules", source_kind="system", confidence=0.5))
    check(ok["provenance"]["source_kind"] == "system", "system в служебном namespace принят")
    check(refusal(store, **base(subject="вторая", namespace="system:rules",
                                source_kind="system", confidence=0.9)) == "provenance_required",
          "высокая уверенность требует stated/document")


def test_recall_and_history() -> None:
    store = new_store()
    stored = store.store(**base(source_kind="stated", source_ref="docs/TZ.md:12",
                                stated_at=990.0, author="владелец"))
    recalled = store.recall(query="тема")
    items = recalled.get("items") or recalled.get("facts") or []
    check(items and items[0]["provenance"]["source_kind"] == "stated",
          "recall отдаёт провенанс", str(items[:1]))
    check(items and items[0]["provenance"]["source_ref"] == "docs/TZ.md:12"
          and items[0]["provenance"]["stated_at"] == 990.0,
          "ссылка и время в recall", str(items[:1]))
    store.replace(fact_id=stored["fact_id"], value="новое", reason="правка", now=1010.0)
    rows = store.conn.execute("SELECT source_kind, source_ref, author FROM fact_history").fetchall()
    check(rows and rows[0]["source_kind"] == "stated" and rows[0]["source_ref"] == "docs/TZ.md:12",
          "история хранит провенанс версии", str([tuple(r) for r in rows]))


def test_migration() -> None:
    path = pathlib.Path(tempfile.mkdtemp(prefix="factprov_")) / "control.sqlite"
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(
        "CREATE TABLE fact (fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,"
        " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
        " confidence REAL NOT NULL DEFAULT 1.0, tags TEXT NOT NULL DEFAULT '',"
        " version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,"
        " updated_at REAL NOT NULL, expires_at REAL, is_deleted INTEGER NOT NULL DEFAULT 0,"
        " path TEXT NOT NULL DEFAULT '', rev_id TEXT NOT NULL DEFAULT '',"
        " agent TEXT NOT NULL DEFAULT '', task TEXT NOT NULL DEFAULT '');"
        "INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,"
        " created_at, updated_at) VALUES('old','default','s','p','v',1,1);")
    conn.commit()
    store = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(fact)")}
    check({"source_kind", "source_ref", "stated_at", "author"} <= columns,
          "миграция добавила четыре колонки", str(sorted(columns)))
    row = conn.execute("SELECT source_kind FROM fact WHERE fact_id='old'").fetchone()
    check(str(row[0]) == "legacy", "старая строка получила legacy", str(row[0]))
    recalled = store.recall(query="s")
    items = recalled.get("items") or recalled.get("facts") or []
    check(items and items[0]["provenance"]["source_kind"] == "legacy",
          "legacy виден в recall", str(items[:1]))


if __name__ == "__main__":
    print(__doc__.splitlines()[0])
    test_default_legacy()
    test_required_source()
    test_derived_and_alias()
    test_bad_and_system()
    test_recall_and_history()
    test_migration()
    print(f"проверок: {PASS}, успешно: {OK}, провалов: {FAIL}")
    sys.exit(1 if FAIL else 0)
