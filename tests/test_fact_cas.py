"""Запись памяти фактов с предусловием версии: проверка и запись — один шаг.

Проверяется поведение, а не наличие параметра:

  1. Замена с совпадающей версией применяется (1 → 2), значение новое.
  2. Замена с устаревшей версией отвергается `version_conflict`; значение
     остаётся прежним, лишней строки истории не появляется.
  3. Отказ называет ожидаемую и текущую версии и помечен `retryable`.
  4. Терминальные отказы (`fact_not_found`, `fact_gone`) не повторяемы.
  5. Без ожидаемой версии поведение прежнее — старые вызовы не ломаются.
  6. Забвение с устаревшей версией не применяется, факт остаётся активным.
  7. Гонка двух соединений на файловой базе: победитель один.
  8. Гонка за ключ в `store` даёт `fact_exists`, а не `sqlite3.IntegrityError`
     (приманка: предварительная проверка отключена — решает индекс).
  9. Провенанс после замены с предусловием не теряется.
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


def file_store(path: str) -> facts_mod.FactStore:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn))


def refusal(fn, *args, **kwargs):
    """Код отказа и detail; пустая пара, если отказа не было."""
    try:
        fn(*args, **kwargs)
    except facts_mod.FactError as exc:
        return exc.code, (exc.detail or {})
    return "", {}


def base(**extra):
    payload = dict(subject="тема", predicate="свойство", value="значение",
                   source_kind="stated", source_ref="docs/TZ.md:12",
                   confidence=0.9, now=1000.0)
    payload.update(extra)
    return payload


class BlindKeyStore(facts_mod.FactStore):
    """Приманка: проверка «активного факта нет» всегда врёт.

    Если отказ `fact_exists` придёт от индекса, а не от этого SELECT, гонка
    действительно закрыта ограничением базы.
    """

    def _active_by_key(self, scope_id, namespace, subject, predicate):
        return None


def test_replace_with_version() -> None:
    store = new_store()
    made = store.store(**base())
    data = store.replace(fact_id=made["fact_id"], value="новое",
                         expected_version=1, now=1001.0)
    check(data["version"] == 2 and data["previous_version"] == 1,
          "замена с совпадающей версией: 1 → 2", str(data))
    check(store.recall(now=1002.0)["facts"][0]["value"] == "новое",
          "значение заменено")


def test_stale_replace() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="первое", expected_version=1,
                  now=1001.0)
    code, detail = refusal(store.replace, fact_id=made["fact_id"], value="второе",
                           expected_version=1, now=1002.0)
    check(code == "version_conflict", "устаревшая версия — отказ", code)
    check(detail.get("expected_version") == 1 and detail.get("current_version") == 2,
          "отказ называет ожидаемую и текущую версии", str(detail))
    check(detail.get("retryable") is True, "отказ повторяем", str(detail))
    check(store.recall(now=1003.0)["facts"][0]["value"] == "первое",
          "значение после отказа прежнее")


def test_no_history_from_refusal() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="первое", expected_version=1,
                  now=1001.0)
    before = len(store.history(fact_id=made["fact_id"])["versions"])
    refusal(store.replace, fact_id=made["fact_id"], value="второе",
            expected_version=1, now=1002.0)
    after = len(store.history(fact_id=made["fact_id"])["versions"])
    check(before == after, "отказ не оставляет строки истории",
          f"{before} → {after}")


def test_without_expected_version() -> None:
    store = new_store()
    made = store.store(**base())
    data = store.replace(fact_id=made["fact_id"], value="без условия", now=1001.0)
    check(data["version"] == 2, "без expected_version поведение прежнее", str(data))


def test_terminal_refusals() -> None:
    store = new_store()
    made = store.store(**base())
    code, detail = refusal(store.replace, fact_id="нет-такого", value="x",
                           expected_version=1)
    check(code == "fact_not_found" and detail.get("retryable") is False,
          "несуществующий факт — терминальный отказ", f"{code} {detail}")
    store.forget(fact_id=made["fact_id"], now=1001.0)
    code, detail = refusal(store.replace, fact_id=made["fact_id"], value="x",
                           expected_version=1)
    check(code == "fact_gone" and detail.get("retryable") is False,
          "замена удалённого — терминальный отказ", f"{code} {detail}")


def test_forget_cas() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="первое", expected_version=1,
                  now=1001.0)
    code, detail = refusal(store.forget, fact_id=made["fact_id"],
                           reason="устарело", expected_version=1, now=1002.0)
    check(code == "version_conflict", "забвение с устаревшей версией — отказ", code)
    active = store.recall(now=1003.0)["facts"]
    check(len(active) == 1, "факт остался активным", str(active))
    done = store.forget(fact_id=made["fact_id"], reason="устарело",
                        expected_version=2, now=1004.0)
    check(done["deleted"] is True and not store.recall(now=1005.0)["facts"],
          "забвение с совпадающей версией применяется", str(done))


def test_two_connections_race() -> None:
    tmp = tempfile.mkdtemp(prefix="ragraf-fact-cas-")
    path = str(pathlib.Path(tmp) / "control.sqlite")
    first = file_store(path)
    made = first.store(**base())
    second = file_store(path)
    # A прочитал версию 1 (recall — то, на чём основано решение).
    seen = second.recall(now=1001.0)["facts"][0]["version"]
    check(seen == 1, "второе соединение видит версию 1", str(seen))
    first.replace(fact_id=made["fact_id"], value="победитель",
                  expected_version=1, now=1002.0)
    code, detail = refusal(second.replace, fact_id=made["fact_id"], value="проигравший",
                           expected_version=seen, now=1003.0)
    check(code == "version_conflict" and detail.get("current_version") == 2,
          "проигравший получает конфликт версии", f"{code} {detail}")
    check(first.recall(now=1004.0)["facts"][0]["value"] == "победитель",
          "значение победителя сохранено")
    check(second.history(fact_id=made["fact_id"])["versions"][-1]["action"] == "replaced",
          "история содержит одну замену, а не две")


def test_store_key_race() -> None:
    blind = BlindKeyStore(types.SimpleNamespace(conn=sqlite3.connect(":memory:")))
    blind.conn.row_factory = sqlite3.Row
    blind._ensure_schema()
    blind.store(**base())
    code, detail = refusal(blind.store, **base(value="второе"))
    check(code == "fact_exists", "гонка за ключ даёт машинный отказ", code)
    check(detail.get("race") is True and detail.get("retryable") is False,
          "отказ помечен как гонка и терминальный", str(detail))


def test_sequential_duplicate() -> None:
    store = new_store()
    store.store(**base())
    code, _ = refusal(store.store, **base(value="второе"))
    check(code == "fact_exists", "повторная запись ключа — fact_exists", code)


def test_provenance_kept() -> None:
    store = new_store()
    made = store.store(**base(author="владелец"))
    store.replace(fact_id=made["fact_id"], value="новое", expected_version=1,
                  now=1001.0)
    versions = store.history(fact_id=made["fact_id"])["versions"]
    old = [item for item in versions if item["version"] == 1][0]
    row = store.conn.execute(
        "SELECT source_ref, author, source_kind FROM fact_history"
        " WHERE fact_id = ? AND version = 1", (made["fact_id"],)
    ).fetchone()
    check(row is not None and row["source_ref"] == "docs/TZ.md:12"
          and row["author"] == "владелец" and row["source_kind"] == "stated",
          "история хранит провенанс версии",
          str(dict(row)) if row is not None else "нет строки")


def test_zero_means_no_precondition() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="первое", expected_version=1,
                  now=1001.0)
    data = store.replace(fact_id=made["fact_id"], value="второе",
                         expected_version=0, now=1002.0)
    check(data["version"] == 3, "expected_version=0 — без предусловия", str(data))


def test_error_not_sqlite() -> None:
    store = new_store()
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="первое", expected_version=1,
                  now=1001.0)
    kind = ""
    try:
        store.replace(fact_id=made["fact_id"], value="второе", expected_version=1,
                      now=1002.0)
    except facts_mod.FactError:
        kind = "FactError"
    except sqlite3.Error:
        kind = "sqlite"
    check(kind == "FactError", "отказ приходит как FactError, не sqlite", kind)


def main() -> int:
    print("=" * 70)
    print("ПАМЯТЬ ФАКТОВ: ЗАПИСЬ С ПРЕДУСЛОВИЕМ ВЕРСИИ")
    print("=" * 70)
    for fn in (test_replace_with_version, test_stale_replace,
               test_no_history_from_refusal, test_without_expected_version,
               test_terminal_refusals, test_forget_cas,
               test_two_connections_race, test_store_key_race,
               test_sequential_duplicate, test_provenance_kept,
               test_zero_means_no_precondition, test_error_not_sqlite):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
