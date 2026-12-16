"""Временная модель факта: интервалы действия, fact_asof, fact_timeline.

Проверяется поведение:

  1. store ставит valid_from = recorded_at = момент, valid_to пуст.
  2. replace закрывает прежний интервал моментом замены, открывает новый.
  3. forget закрывает интервал и сохраняет причину; факт остаётся в истории.
  4. history хранит valid_from/valid_to/recorded_at и причину закрытия.
  5. fact_asof (asof): на момент середины жизни — прежнее значение;
     на момент после замены — новое; на момент после забвения — значение есть
     с deleted_later=true; до создания — пусто.
  6. Интервал полуоткрытый [valid_from, valid_to): момент закрытия уже не входит,
     момент открытия — входит.
  7. Дата строкой ГГГГ-ММ-ДД равна полуночи UTC тех суток.
  8. fact_timeline отдаёт интервалы и причины закрытия без дублей.
  9. Миграция старой базы (без колонок времени) проставляет valid_from из
     created_at и закрывает забытые моментом updated_at.
"""

from __future__ import annotations

import datetime
import pathlib
import sqlite3
import sys
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import facts as facts_mod  # noqa: E402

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


def new_store() -> facts_mod.FactStore:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn))


def base(**extra):
    payload = dict(subject="тема", predicate="свойство", value="первое",
                   source_kind="stated", source_ref="docs/TZ.md:12",
                   confidence=0.9, now=1000.0)
    payload.update(extra)
    return payload


def test_store_sets_interval() -> None:
    store = new_store()
    made = store.store(**base())
    fact = store.recall(now=1001.0)["facts"][0]
    check(fact["valid_from"] == 1000.0 and fact["recorded_at"] == 1000.0
          and fact["valid_to"] is None, "store ставит valid_from и recorded_at", str(fact))
    check(made["fact_id"] == fact["fact_id"], "факт записан")


def test_replace_closes_interval() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="второе", reason="уточнили",
                  expected_version=1, now=2000.0)
    active = store.recall(now=2001.0)["facts"][0]
    check(active["valid_from"] == 2000.0 and active["valid_to"] is None,
          "новая версия открыта с момента замены", str(active))
    old = store.history(fact_id=made["fact_id"])["versions"][0]
    check(old["valid_from"] == 1000.0 and old["valid_to"] == 2000.0,
          "прежняя версия закрыта моментом замены", str(old))
    check(old["reason"] == "уточнили" and old["action"] == "replaced",
          "история хранит причину и действие", str(old))
    check(old["recorded_at"] == 1000.0, "recorded_at — момент фиксации версии", str(old))


def test_forget_closes_and_reason() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="второе", reason="шаг 1",
                  expected_version=1, now=2000.0)
    store.forget(fact_id=made["fact_id"], reason="устарело", now=3000.0)
    versions = store.history(fact_id=made["fact_id"])["versions"]
    forgotten = [v for v in versions if v["action"] == "forgotten"]
    check(len(forgotten) == 1 and forgotten[0]["valid_to"] == 3000.0
          and forgotten[0]["reason"] == "устарело",
          "забвение закрывает интервал с причиной", str(forgotten))
    check(not store.recall(now=3001.0)["facts"], "забытый факт скрыт из recall")


def test_asof_returns_history_value() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="второе", reason="шаг 1",
                  expected_version=1, now=2000.0)
    before = store.asof(at=1500.0)
    check(len(before["facts"]) == 1 and before["facts"][0]["value"] == "первое",
          "на момент до замены — прежнее значение", str(before))
    check(before["facts"][0]["superseded_later"] is True
          and before["facts"][0]["deleted_later"] is False,
          "заменённая позже версия помечена superseded_later", str(before["facts"][0]))
    after = store.asof(at=2500.0)
    check(len(after["facts"]) == 1 and after["facts"][0]["value"] == "второе",
          "на момент после замены — новое значение", str(after))
    check(after["facts"][0]["superseded_later"] is False
          and after["facts"][0]["deleted_later"] is False,
          "действующая версия не помечена закрытой", str(after["facts"][0]))


def test_asof_forgotten() -> None:
    store = new_store()
    made = store.store(**base())
    store.forget(fact_id=made["fact_id"], reason="устарело", now=3000.0)
    past = store.asof(at=2500.0)
    check(len(past["facts"]) == 1 and past["facts"][0]["deleted_later"] is True,
          "забытый позже факт виден на момент до забвения", str(past))
    check(not store.asof(at=3500.0)["facts"],
          "после момента забвения интервал закрыт")
    check(not store.recall(now=2500.0)["facts"], "recall при этом молчит")


def test_asof_boundaries() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="второе", expected_version=1,
                  now=2000.0)
    at_start = store.asof(at=1000.0)["facts"]
    check(len(at_start) == 1 and at_start[0]["value"] == "первое",
          "момент открытия входит в интервал", str(at_start))
    at_end = store.asof(at=2000.0)["facts"]
    check(len(at_end) == 1 and at_end[0]["value"] == "второе",
          "момент закрытия уже не входит: интервал полуоткрытый", str(at_end))
    check(not store.asof(at=999.0)["facts"], "до создания — пусто")


def test_asof_date_string() -> None:
    store = new_store()
    day = datetime.datetime(2026, 12, 15, tzinfo=datetime.timezone.utc).timestamp()
    made = store.store(**base(now=day - 3600.0))
    check(not store.asof(at="2026-12-14")["facts"],
          "день до создания — пусто (дата как полночь UTC)")
    hit = store.asof(at="2026-12-15")["facts"]
    check(len(hit) == 1 and hit[0]["fact_id"] == made["fact_id"],
          "дата ГГГГ-ММ-ДД равна полуночи UTC", str(hit))


def test_asof_filters() -> None:
    store = new_store()
    store.store(**base(subject="тема", predicate="a"))
    store.store(**base(subject="другая", predicate="b"))
    got = store.asof(at=1500.0, subject="другая")["facts"]
    check(len(got) == 1 and got[0]["subject"] == "другая",
          "фильтр по ключу работает", str(got))
    bad = ""
    try:
        store.asof(at="не-дата")
    except facts_mod.FactError as exc:
        bad = exc.code
    check(bad == "bad_date", "неразобранная дата — машинный отказ", bad)


def test_timeline() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="второе", reason="шаг 1",
                  expected_version=1, now=2000.0)
    store.forget(fact_id=made["fact_id"], reason="устарело", now=3000.0)
    data = store.timeline(fact_id=made["fact_id"])
    rows = data["intervals"]
    check(len(rows) == 2, "две версии — два интервала без дублей", str(rows))
    by_version = {row["version"]: row for row in rows}
    check(by_version[1]["action"] == "replaced"
          and by_version[1]["valid_to"] == 2000.0
          and by_version[1]["reason"] == "шаг 1",
          "интервал v1 закрыт заменой с причиной", str(by_version.get(1)))
    check(by_version[2]["action"] == "forgotten"
          and by_version[2]["valid_to"] == 3000.0
          and by_version[2]["reason"] == "устарело",
          "интервал v2 закрыт забвением с причиной", str(by_version.get(2)))


def test_timeline_active() -> None:
    store = new_store()
    made = store.store(**base())
    rows = store.timeline(fact_id=made["fact_id"])["intervals"]
    check(len(rows) == 1 and rows[0]["action"] == "active"
          and rows[0]["valid_to"] is None,
          "действующий факт — интервал без конца", str(rows))


def test_migration_old_base() -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        "CREATE TABLE fact (fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,"
        " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
        " confidence REAL NOT NULL DEFAULT 1.0, tags TEXT NOT NULL DEFAULT '',"
        " version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,"
        " updated_at REAL NOT NULL, expires_at REAL, is_deleted INTEGER NOT NULL DEFAULT 0,"
        " path TEXT NOT NULL DEFAULT '', rev_id TEXT NOT NULL DEFAULT '',"
        " agent TEXT NOT NULL DEFAULT '', task TEXT NOT NULL DEFAULT '');"
        "CREATE UNIQUE INDEX idx_fact_identity ON fact(namespace, subject, predicate)"
        " WHERE is_deleted = 0;"
        "CREATE TABLE fact_history (history_id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " fact_id TEXT NOT NULL, version INTEGER NOT NULL, namespace TEXT NOT NULL,"
        " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
        " confidence REAL NOT NULL, tags TEXT NOT NULL DEFAULT '',"
        " created_at REAL NOT NULL, superseded_at REAL NOT NULL, action TEXT NOT NULL);"
        "INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,"
        " created_at, updated_at, is_deleted) VALUES"
        " ('a', 'default', 's', 'p', 'v', 100, 100, 0),"
        " ('b', 'default', 's', 'q', 'v', 100, 400, 1);"
        "INSERT INTO fact_history(fact_id, version, namespace, subject, predicate,"
        " object_value, confidence, created_at, superseded_at, action) VALUES"
        " ('a', 1, 'default', 's', 'p', 'old', 1.0, 50, 100, 'replaced');")
    store = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    rows = {row["fact_id"]: row for row in conn.execute("SELECT * FROM fact")}
    check(rows["a"]["valid_from"] == 100 and rows["a"]["valid_to"] is None
          and rows["a"]["recorded_at"] == 100,
          "активная строка: valid_from из created_at, без конца", str(dict(rows["a"])))
    check(rows["b"]["valid_to"] == 400, "забытая строка закрыта моментом updated_at",
          str(dict(rows["b"])))
    hist = conn.execute("SELECT * FROM fact_history").fetchone()
    check(hist["valid_from"] == 50 and hist["valid_to"] == 100,
          "история закрыта моментом замены", str(dict(hist)))


def test_asof_on_migrated_base() -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        "CREATE TABLE fact (fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,"
        " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
        " confidence REAL NOT NULL DEFAULT 1.0, tags TEXT NOT NULL DEFAULT '',"
        " version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL,"
        " updated_at REAL NOT NULL, expires_at REAL, is_deleted INTEGER NOT NULL DEFAULT 0,"
        " path TEXT NOT NULL DEFAULT '', rev_id TEXT NOT NULL DEFAULT '',"
        " agent TEXT NOT NULL DEFAULT '', task TEXT NOT NULL DEFAULT '');"
        "CREATE UNIQUE INDEX idx_fact_identity ON fact(namespace, subject, predicate)"
        " WHERE is_deleted = 0;"
        "CREATE TABLE fact_history (history_id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " fact_id TEXT NOT NULL, version INTEGER NOT NULL, namespace TEXT NOT NULL,"
        " subject TEXT NOT NULL, predicate TEXT NOT NULL, object_value TEXT NOT NULL,"
        " confidence REAL NOT NULL, tags TEXT NOT NULL DEFAULT '',"
        " created_at REAL NOT NULL, superseded_at REAL NOT NULL, action TEXT NOT NULL);"
        "INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,"
        " created_at, updated_at, is_deleted) VALUES ('a', 'default', 's', 'p', 'new', 100, 100, 0);"
        "INSERT INTO fact_history(fact_id, version, namespace, subject, predicate,"
        " object_value, confidence, created_at, superseded_at, action) VALUES"
        " ('a', 1, 'default', 's', 'p', 'old', 1.0, 50, 100, 'replaced');")
    store = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    check(store.asof(at=75.0)["facts"][0]["value"] == "old",
          "на мигрированной базе asof видит историческую версию")
    check(store.asof(at=150.0)["facts"][0]["value"] == "new",
          "и активную версию")


def main() -> int:
    print("=" * 70)
    print("ПАМЯТЬ ФАКТОВ: ВРЕМЕННАЯ МОДЕЛЬ (valid_from/valid_to, asof, timeline)")
    print("=" * 70)
    for fn in (test_store_sets_interval, test_replace_closes_interval,
               test_forget_closes_and_reason, test_asof_returns_history_value,
               test_asof_forgotten, test_asof_boundaries, test_asof_date_string,
               test_asof_filters, test_timeline, test_timeline_active,
               test_migration_old_base, test_asof_on_migrated_base):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
