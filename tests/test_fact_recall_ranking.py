"""Поиск по фактам: FTS5, порядок выдачи, балл, as_of — поведение.

Проверяется поведение:

  1. Вызов без новых параметров возвращает прежний формат и порядок.
  2. FTS5 находит слово и префикс, но НЕ словоформу (морфологии нет —
     названная граница; приманка против ожидания «как LIKE»).
  3. FTS синхронизируется в транзакциях store / replace / forget.
  4. Миграция старой базы: importance=5, FTS наполнен только активными.
  5. min_confidence, confidence/importance-порядок, tie-break по fact_id DESC.
  6. relevance: балл в фактах, веса в ответе, релевантность/свежесть/важность
     влияют на порядок; пустой запрос не ломает расчёт.
  7. Спецсимволы и служебные слова FTS не исполняются как синтаксис.
  8. importance переживает replace без параметра и меняется с параметром.
  9. as_of: что действовало на момент, включая забытые позже (deleted_later).
 10. Машинные отказы: bad_order, bad_confidence, bad_date, bad_importance.
"""

from __future__ import annotations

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
    payload = dict(subject="тема", predicate="свойство", value="значение",
                   source_kind="stated", source_ref="docs/TZ.md:12",
                   confidence=0.9, now=1000.0)
    payload.update(extra)
    return payload


def refusal(fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except facts_mod.FactError as exc:
        return exc.code
    return ""


def test_default_format() -> None:
    store = new_store()
    store.store(**base(subject="A", value="первое", now=1000.0))
    store.store(**base(subject="B", value="второе", now=2000.0))
    data = store.recall(now=3000.0)
    check(set(data.keys()) == {"facts", "total", "expired_hidden", "now", "source"},
          "default recall: прежний формат (нет новых ключей)", str(sorted(data)))
    check([f["subject"] for f in data["facts"]] == ["B", "A"],
          "default recall: свежие первыми (updated_at DESC)", str(data["facts"]))


def test_fts_prefix_not_morphology() -> None:
    store = new_store()
    store.store(**base(subject="версия прошивки", value="описание"))
    got = store.recall(query="версия", order_by="relevance", now=1500.0)
    check(len(got["facts"]) == 1, "FTS: слово найдено", str(got))
    prefix = store.recall(query="верс", order_by="relevance", now=1500.0)
    check(len(prefix["facts"]) == 1, "FTS: префикс находит слово", str(prefix))
    morph = store.recall(query="версии", order_by="relevance", now=1500.0)
    check(morph["facts"] == [],
          "FTS: словоформа не находится — морфологии нет (приманка)", str(morph))


def test_fts_sync() -> None:
    store = new_store()
    made = store.store(**base(subject="альфа", value="старое слово"))
    check(len(store.recall(query="альфа", order_by="relevance")["facts"]) == 1,
          "FTS: после store найден")
    store.replace(fact_id=made["fact_id"], value="новое слово", now=1100.0)
    check(store.recall(query="альфа", order_by="relevance")["facts"] != [],
          "FTS: после replace факт найден по новому значению")
    check(store.recall(query="старое", order_by="relevance")["facts"] == [],
          "FTS: старое значение после replace не находится")
    store.forget(fact_id=made["fact_id"], reason="тест", now=1200.0)
    check(store.recall(query="новое", order_by="relevance")["facts"] == [],
          "FTS: забытый факт не находится")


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
        " ('a', 'default', 'версия', 'p', 'живой', 100, 100, 0),"
        " ('b', 'default', 'версия', 'q', 'удалённый', 100, 100, 1);")
    store = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    rows = {row["fact_id"]: row for row in conn.execute("SELECT * FROM fact")}
    check(rows["a"]["importance"] == 5 and rows["b"]["importance"] == 5,
          "миграция: importance=5 у старых строк", str(dict(rows["a"])))
    got = store.recall(query="версия", order_by="relevance", now=150.0)
    check([f["fact_id"] for f in got["facts"]] == ["a"],
          "миграция: FTS наполнен только активными фактически", str(got))
    conn.execute("INSERT INTO fact_fts(fact_id, namespace, subject, predicate, object_value)"
                 " VALUES ('ghost','default','x','y','z')")
    store2 = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    count = conn.execute("SELECT count(*) FROM fact_fts WHERE fact_id='ghost'").fetchone()[0]
    check(count == 0, "миграция: лишняя строка FTS удалена", str(count))
    _ = store2


def test_min_confidence_and_orders() -> None:
    store = new_store()
    store.store(**base(subject="низкая", value="a", confidence=0.4, now=1000.0))
    store.store(**base(subject="высокая", value="b", confidence=0.95, now=1001.0))
    got = store.recall(min_confidence=0.8, now=1500.0)
    check([f["subject"] for f in got["facts"]] == ["высокая"]
          and got["min_confidence"] == 0.8,
          "min_confidence отсекает слабый факт", str(got))
    conf = store.recall(order_by="confidence", now=1500.0)
    check([f["subject"] for f in conf["facts"]] == ["высокая", "низкая"],
          "order_by=confidence: выше достоверность — выше место", str(conf["facts"]))
    store.store(**base(subject="важный", value="c", importance=9, now=1002.0))
    imp = store.recall(order_by="importance", now=1500.0)
    check(imp["facts"][0]["subject"] == "важный",
          "order_by=importance: важность 9 первой", str(imp["facts"]))
    tie = new_store()
    tie.store(**base(subject="A", value="x", confidence=0.9, now=1000.0))
    tie.store(**base(subject="B", value="y", confidence=0.9, now=1000.0))
    tied = tie.recall(order_by="confidence", now=1500.0)
    ids = [f["fact_id"] for f in tied["facts"]]
    check(ids == sorted(ids, reverse=True),
          "tie-break: fact_id DESC при равных оценках", str(ids))


def test_relevance_score() -> None:
    store = new_store()
    store.store(**base(subject="версия прошивки", value="текст", now=1000.0))
    store.store(**base(subject="другое", value="слово версия в значении", now=1001.0))
    got = store.recall(query="версия", order_by="relevance", now=1500.0)
    check(set(got.get("weights", {})) == {"relevance", "confidence", "recency", "importance"},
          "relevance: веса в ответе", str(got.get("weights")))
    check(all("score" in f for f in got["facts"]),
          "relevance: у каждого факта есть score", str(got["facts"]))
    scores = [f["score"] for f in got["facts"]]
    check(scores == sorted(scores, reverse=True),
          "relevance: порядок по убыванию балла", str(scores))
    check(len(got["facts"]) == 2, "relevance: оба факта про слово найдены")


def test_recency_and_importance_weights() -> None:
    old = new_store()
    old.store(**base(subject="тема версия", value="x", now=1000.0))
    new = new_store()
    new.store(**base(subject="тема версия", value="x", now=1000.0))
    new.store(**base(subject="тема вторая", value="y", now=1000.0 + 200 * facts_mod.DAY))
    got_new = new.recall(query="тема", order_by="relevance",
                         now=1000.0 + 200 * facts_mod.DAY)
    check(got_new["facts"][0]["subject"].startswith("тема вторая"),
          "recency: свежий факт выше старого при равной релевантности",
          str(got_new["facts"]))
    imp = new_store()
    imp.store(**base(subject="тема раз", value="x", importance=2, now=1000.0))
    imp.store(**base(subject="тема два", value="y", importance=9, now=1000.0))
    got_imp = imp.recall(query="тема", order_by="relevance", now=1001.0)
    check(got_imp["facts"][0]["importance"] == 9,
          "importance: важный факт выше при равной релевантности",
          str(got_imp["facts"]))
    _ = old


def test_special_chars_query() -> None:
    store = new_store()
    store.store(**base(subject="операция", value="AND OR NOT NEAR в тексте"))
    got = store.recall(query="AND OR", order_by="relevance", now=1500.0)
    check(len(got["facts"]) == 1,
          "служебные слова FTS экранированы и не ломают запрос", str(got))
    store.store(**base(subject="точки", value="a...b"))
    dot = store.recall(query="...", order_by="relevance", now=1500.0)
    check(len(dot["facts"]) == 1,
          "запрос без слов — LIKE по подстроке", str(dot))


def test_replace_importance() -> None:
    store = new_store()
    made = store.store(**base(subject="важное", value="v", importance=8))
    check(made["importance"] == 8, "store: importance сохранена", str(made))
    store.replace(fact_id=made["fact_id"], value="v2", now=1100.0)
    fact = store.recall(now=1200.0)["facts"][0]
    check(fact["importance"] == 8,
          "replace без importance: важность не меняется", str(fact))
    store.replace(fact_id=made["fact_id"], value="v3", importance=3, now=1300.0)
    fact = store.recall(now=1400.0)["facts"][0]
    check(fact["importance"] == 3, "replace с importance: меняется", str(fact))


def test_as_of_recall() -> None:
    store = new_store()
    made = store.store(**base(subject="курс", value="первое", now=1000.0))
    store.replace(fact_id=made["fact_id"], value="второе", reason="смена",
                  expected_version=1, now=2000.0)
    store.forget(fact_id=made["fact_id"], reason="устарело", now=3000.0)
    first = store.recall(as_of=1500.0, order_by="confidence", now=3500.0)
    check(len(first["facts"]) == 1 and first["facts"][0]["value"] == "первое"
          and first["facts"][0]["superseded_later"] is True,
          "as_of: на 1500 действовала первая версия", str(first))
    second = store.recall(as_of=2500.0, order_by="confidence", now=3500.0)
    check(len(second["facts"]) == 1 and second["facts"][0]["value"] == "второе"
          and second["facts"][0]["deleted_later"] is True,
          "as_of: на 2500 действовала вторая, забыта позже", str(second))
    check(store.recall(as_of=3500.0, order_by="confidence", now=3500.0)["facts"] == [],
          "as_of: после закрытия интервала — пусто")
    filtered = store.recall(query="второе", as_of=2500.0,
                            order_by="confidence", now=3500.0)
    check(len(filtered["facts"]) == 1, "as_of: фильтр по слову применяется")
    empty = store.recall(query="нетакого", as_of=2500.0, order_by="confidence",
                         now=3500.0)
    check(empty["facts"] == [], "as_of: слово вне текста — пусто")


def test_errors() -> None:
    store = new_store()
    store.store(**base())
    check(refusal(store.recall, order_by="foo") == "bad_order",
          "order_by вне словаря — bad_order")
    check(refusal(store.recall, min_confidence=1.5) == "bad_confidence",
          "min_confidence вне 0..1 — bad_confidence")
    check(refusal(store.recall, as_of="не-дата") == "bad_date",
          "неразобранный as_of — bad_date")
    check(refusal(store.store, **base(subject="S2", value="v", importance=11))
          == "bad_importance", "importance=11 — bad_importance")
    check(refusal(store.store, **base(subject="S3", value="v", importance="x"))
          == "bad_importance", "importance не число — bad_importance")
    made = store.recall(now=1500.0)["facts"][0]
    check(refusal(store.replace, fact_id=made["fact_id"], value="v",
                  importance=0) == "bad_importance",
          "replace importance=0 — bad_importance")


def test_relevance_empty_query_and_determinism() -> None:
    store = new_store()
    store.store(**base(subject="A", value="x", now=1000.0))
    store.store(**base(subject="B", value="y", now=1000.0))
    got = store.recall(order_by="relevance", now=1500.0)
    check(len(got["facts"]) == 2 and all("score" in f for f in got["facts"])
          and got["weights"]["relevance"] == facts_mod.RECALL_WEIGHTS["relevance"],
          "пустой запрос не ломает relevance-расчёт", str(got))
    ids = [f["fact_id"] for f in got["facts"]]
    again = [f["fact_id"] for f in store.recall(order_by="relevance", now=1500.0)["facts"]]
    check(ids == again and ids == sorted(ids, reverse=True),
          "детерминизм: равные баллы — fact_id DESC", str(ids))


def test_expired_hidden_extended() -> None:
    store = new_store()
    store.store(**base(subject="истекающий", value="x", ttl_days=1, now=1000.0))
    later = 1000.0 + 2 * facts_mod.DAY
    got = store.recall(now=later, order_by="importance")
    check(got["facts"] == [] and got["expired_hidden"] == 1,
          "расширенный путь тоже считает скрытые истёкшие", str(got))


def main() -> int:
    print("=" * 70)
    print("ПОИСК ПО ФАКТАМ: FTS5, ПОРЯДОК ВЫДАЧИ, БАЛЛ, AS_OF")
    print("=" * 70)
    for fn in (test_default_format, test_fts_prefix_not_morphology,
               test_fts_sync, test_migration_old_base,
               test_min_confidence_and_orders, test_relevance_score,
               test_recency_and_importance_weights, test_special_chars_query,
               test_replace_importance, test_as_of_recall, test_errors,
               test_relevance_empty_query_and_determinism,
               test_expired_hidden_extended):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
