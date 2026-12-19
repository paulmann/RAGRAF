"""Срок жизни факта по классам знания: TTL_CLASSES вместо одного ttl_days.

Проверяется поведение:

  1. Каждый класс даёт свой expires_at = now + days*86400; identity/rule — None.
  2. Явный ttl_days (включая 0) переопределяет класс; ttl_source=explicit,
     ttl_class остаётся названным.
  3. Неизвестный класс — отказ bad_ttl_class с перечнем классов; строки нет.
  4. Истечение только скрывает: recall прячет, include_expired показывает с
     пометкой expired, число строк в таблице не изменилось.
  5. replace без ttl_days срок НЕ продлевает; с явным ttl_days — пересчитывает.
  6. ttl_class="" без ttl_days — прежнее поведение (expires_at None, default).
  7. Отрицательный ttl_days — bad_ttl даже при заданном классе.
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


def test_each_class_days() -> None:
    store = new_store()
    for index, (name, days) in enumerate(sorted(facts_mod.TTL_CLASSES.items())):
        made = store.store(**base(subject=f"тема-{index}", predicate=name,
                                  ttl_class=name, now=1000.0))
        expected = 1000.0 + days * facts_mod.DAY if days > 0 else None
        check(made["expires_at"] == expected
              and made["ttl_class"] == name and made["ttl_days"] == days
              and made["ttl_source"] == "class",
              f"класс {name}: {days} сут → expires_at {expected}", str(made))
    names = set(facts_mod.TTL_CLASSES)
    check(names == {"identity", "topic", "stance", "tone", "link", "rule"},
          "словарь классов закрыт и назван", str(sorted(names)))
    check(facts_mod.TTL_CLASSES["identity"] == 0 and facts_mod.TTL_CLASSES["rule"] == 0
          and facts_mod.TTL_CLASSES["topic"] == 90,
          "значения классов: identity 0, rule 0, topic 90", str(facts_mod.TTL_CLASSES))


def test_explicit_overrides_class() -> None:
    store = new_store()
    made = store.store(**base(subject="явный", ttl_class="topic", ttl_days=3, now=1000.0))
    check(made["ttl_days"] == 3 and made["ttl_source"] == "explicit"
          and made["ttl_class"] == "topic"
          and made["expires_at"] == 1000.0 + 3 * facts_mod.DAY,
          "явный ttl_days переопределяет класс", str(made))
    zero = store.store(**base(subject="ноль", predicate="p2", ttl_class="topic",
                              ttl_days=0, now=1000.0))
    check(zero["expires_at"] is None and zero["ttl_source"] == "explicit"
          and zero["ttl_days"] == 0,
          "явный ttl_days=0 — бессрочно, даже при классе", str(zero))


def test_unknown_class() -> None:
    store = new_store()
    code = refusal(store.store, **base(subject="неизвестный", ttl_class="topic2"))
    check(code == "bad_ttl_class", "неизвестный класс — bad_ttl_class", code)
    count = store.conn.execute("SELECT count(*) FROM fact").fetchone()[0]
    check(count == 0, "после отказа строка не записана", str(count))


def test_expiration_only_hides() -> None:
    store = new_store()
    store.store(**base(subject="настроение", ttl_class="tone", now=1000.0))
    later = 1000.0 + 15 * facts_mod.DAY  # tone — 14 суток
    hidden = store.recall(now=later)
    check(hidden["facts"] == [] and hidden["expired_hidden"] == 1,
          "истёкший по классу скрыт из обычного recall", str(hidden))
    shown = store.recall(now=later, include_expired=True)
    check(len(shown["facts"]) == 1 and shown["facts"][0]["expired"] is True,
          "include_expired показывает истёкший с пометкой", str(shown))
    count = store.conn.execute("SELECT count(*) FROM fact").fetchone()[0]
    check(count == 1, "истечение не удаляет строку", str(count))


def test_replace_keeps_deadline() -> None:
    store = new_store()
    made = store.store(**base(subject="тема", ttl_class="topic", now=1000.0))
    old_expires = made["expires_at"]
    store.replace(fact_id=made["fact_id"], value="второе", now=2000.0)
    active = store.recall(now=3000.0)["facts"][0]
    check(active["expires_at"] == old_expires,
          "replace без ttl_days срок не продлевает", str(active))
    store.replace(fact_id=made["fact_id"], value="третье", ttl_days=30, now=4000.0)
    active = store.recall(now=5000.0)["facts"][0]
    check(active["expires_at"] == 4000.0 + 30 * facts_mod.DAY,
          "replace с явным ttl_days пересчитывает срок", str(active))


def test_defaults_and_bad_ttl() -> None:
    store = new_store()
    plain = store.store(**base(subject="простое"))
    check(plain["expires_at"] is None and plain["ttl_source"] == "default"
          and plain["ttl_days"] == 0 and plain["ttl_class"] == "",
          "без класса и ttl_days — прежнее бессрочное умолчание", str(plain))
    code = refusal(store.store, **base(subject="минус", ttl_class="topic", ttl_days=-1))
    check(code == "bad_ttl", "отрицательный ttl_days — bad_ttl даже с классом", code)


def main() -> int:
    print("=" * 70)
    print("СРОК ЖИЗНИ ФАКТА ПО КЛАССАМ ЗНАНИЯ")
    print("=" * 70)
    for fn in (test_each_class_days, test_explicit_overrides_class,
               test_unknown_class, test_expiration_only_hides,
               test_replace_keeps_deadline, test_defaults_and_bad_ttl):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
