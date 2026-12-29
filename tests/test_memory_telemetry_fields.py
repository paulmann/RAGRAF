"""Телеметрия памяти: поля фактов в журнале вызовов и блок `memory` сводки.

Идея `memory-telemetry-fields` (27.12.2026). Проверяется поведение:

  1. `memory_fields`: expired_hidden и машинный код отказа (из refused.code
     или из текста `FactError: <code>: …`); не-memory вызов → (None, "").
  2. Запись fact_recall с expired_hidden → expired_hidden_total в сводке;
     вызов без него не пишет 0 (NULL = «не измерялось»).
  3. recall: calls / answered / empty / empty_rate, p95 — реальное наблюдение
     (nearest-rank).
  4. Отказы по кодам: {"fact_exists": 1}.
  5. extracted (успешные fact_store) и confirmed (успешные fact_observe) —
     РАЗНЫЕ числа; доступ не сигнал истинности.
  6. by_query: попадания по аргументу fact_recall (arg_digest).
  7. Классы TTL активных фактов — из живой таблицы fact (ttl_class на строке);
     без таблицы fact → None, не исключение.
  8. Значения фактов в журнал не попадают (проверка по сырым строкам).
  9. Старая база (колонок нет) → 0/None, не ошибка.

Запуск: python tests/test_memory_telemetry_fields.py
"""
from __future__ import annotations

import atexit
import pathlib
import shutil
import sqlite3
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import facts, store  # noqa: E402
from ragraf.telemetry import CallRecord, Telemetry, memory_fields  # noqa: E402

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


TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-mem-tel-"))
atexit.register(lambda: shutil.rmtree(TMP, ignore_errors=True))


class Control:
    """Контрольное хранилище в песочнице: своя control.sqlite."""

    def __init__(self, name: str) -> None:
        self.path = TMP / f"{name}.sqlite"
        self.conn = store.connect(self.path)
        store.init_control(self.conn)


def rec(op: str, *, found: bool = True, fact_count: int = 0, ms: float = 5.0,
        error: str | None = None, arg_digest: str = "",
        hidden: int | None = None, code: str = "") -> CallRecord:
    # Как фасад: код отказа вычисляется из конверта/текста ошибки функцией
    # memory_fields; здесь — тот же расчёт, чтобы запись была как в жизни.
    if not code and error:
        code = memory_fields(op, None, error)[1]
    return CallRecord(op=op, rev_id="rev-1", capability="full", duration_ms=ms,
                      found=found, fact_count=fact_count, facts_with_span=0,
                      result_chars=100, error=error, tool="selftest",
                      arg_hash="", arg_digest=arg_digest,
                      mem_expired_hidden=hidden, mem_refused_code=code)


def main() -> int:
    print("1. memory_fields: разбор полей")
    check(memory_fields("fact_recall", {"expired_hidden": 3}, None) == (3, ""),
          "expired_hidden читается с верхнего поля ответа")
    check(memory_fields("fact_store", {"refused": {"code": "fact_exists"}},
                        "FactError: fact_exists: занято") == (None, "fact_exists"),
          "код отказа — из конверта refused")
    check(memory_fields("fact_store", None, "FactError: bad_ttl: вне диапазона") == (None, "bad_ttl"),
          "код отказа — из текста FactError")
    check(memory_fields("search", {"result": [], "found": False}, None) == (None, ""),
          "не-memory вызов → (None, \"\"), а не 0")
    check(memory_fields("fact_recall", {"expired_hidden": True}, None) == (None, ""),
          "bool не принимается за число скрытых")

    print("2. Журнал: поля пишутся; вызов без них — NULL")
    control = Control("mem")
    tel = Telemetry(control, tool="selftest", agent="Probe")
    fs = facts.FactStore(control)
    fs.store(subject="таблица users", predicate="писать нельзя",
             value="СЕКРЕТНОЕ-ЗНАЧЕНИЕ-12345", namespace="проект",
             ttl_class="topic", now=1000.0)

    tel.record(rec("fact_store", found=True, ms=3.0))
    tel.record(rec("fact_observe", found=True, ms=4.0))
    tel.record(rec("fact_recall", found=True, fact_count=2, ms=10.0,
                   arg_digest="users", hidden=1))
    tel.record(rec("fact_recall", found=False, fact_count=0, ms=20.0,
                   arg_digest="users", hidden=0))
    tel.record(rec("fact_recall", found=False, fact_count=0, ms=30.0,
                   arg_digest="orders", error="FactError: bad_ttl: плохо"))
    tel.record(rec("fact_recall", found=False, fact_count=0, ms=40.0,
                   arg_digest="orders", code="fact_exists",
                   error="FactError: fact_exists: занято"))
    tel.record(rec("search", found=True, fact_count=1, ms=7.0))

    raw = control.conn.execute(
        "SELECT op, mem_expired_hidden, mem_refused_code FROM usage_call"
        " ORDER BY id").fetchall()
    by_op = [(r["op"], r["mem_expired_hidden"], r["mem_refused_code"]) for r in raw]
    check(by_op[0] == ("fact_store", None, None) and by_op[-1] == ("search", None, None),
          "у вызовов без полей — NULL, не 0", str(by_op))
    check(by_op[2] == ("fact_recall", 1, None),
          "fact_recall с expired_hidden=1 записан", str(by_op[2]))
    check(by_op[3] == ("fact_recall", 0, None) and by_op[4][2] == "bad_ttl"
          and by_op[5][2] == "fact_exists",
          "код из ошибки записан отдельным полем (bad_ttl, fact_exists); без кода — NULL",
          str(by_op[3:6]))
    joined = " ".join(str(v) for row in raw for v in row)
    check("СЕКРЕТНОЕ-ЗНАЧЕНИЕ-12345" not in joined,
          "значение факта в журнал не попало")

    s = tel.summary()
    mem = s.get("memory") or {}
    check(mem.get("calls") == 6, "memory.calls = 6 операций памяти (search не в счёт)",
          str(mem.get("calls")))
    check(mem.get("expired_hidden_total") == 1,
          "expired_hidden_total = 1", str(mem.get("expired_hidden_total")))
    rec_block = mem.get("recall") or {}
    check(rec_block.get("calls") == 4 and rec_block.get("answered") == 2,
          "recall: 4 вызова, 2 отвеченных (два отказа с ошибкой — не отвеченные)",
          str(rec_block))
    check(rec_block.get("empty") == 1,
          "recall: 1 пустой среди отвеченных (fact_count=0 без ошибки)",
          str(rec_block))
    check(abs(float(rec_block.get("empty_rate") or 0) - 0.5) < 1e-4,
          "empty_rate = 1/2", str(rec_block.get("empty_rate")))
    check(rec_block.get("p95_ms") == 40.0,
          "p95 recall = 40.0 (nearest-rank, реальное наблюдение)",
          str(rec_block.get("p95_ms")))
    check(mem.get("refused_by_code") == {"bad_ttl": 1, "fact_exists": 1},
          "отказы по кодам: bad_ttl 1, fact_exists 1", str(mem.get("refused_by_code")))
    check(mem.get("extracted") == 1 and mem.get("confirmed") == 1,
          "extracted (fact_store) и confirmed (fact_observe) — раздельные числа",
          str((mem.get("extracted"), mem.get("confirmed"))))
    tel.record(rec("fact_store", found=False, error="FactError: fact_exists: занято"))
    s2 = tel.summary()
    check((s2["memory"]["extracted"], s2["memory"]["confirmed"]) == (1, 1),
          "неуспешный fact_store не увеличивает extracted",
          str((s2["memory"]["extracted"], s2["memory"]["confirmed"])))
    top = (mem.get("by_query") or [])
    users = next((q for q in top if q["arg_digest"] == "users"), None)
    orders = next((q for q in top if q["arg_digest"] == "orders"), None)
    check(users and users["calls"] == 2 and users["hits"] == 1 and abs(users["hit_rate"] - 0.5) < 1e-4,
          "by_query: users 1 попадание из 2 (0.5)", str(users))
    check(orders and orders["calls"] == 2 and orders["hits"] == 0,
          "by_query: orders 0 попаданий", str(orders))
    check(mem.get("ttl_classes") == {"topic": 1},
          "классы TTL активных фактов: topic 1", str(mem.get("ttl_classes")))
    check(mem.get("facts_active") == 1 and mem.get("facts_confirmed") == 0,
          "facts_active=1, facts_confirmed=0 (наблюдений < 2)",
          str((mem.get("facts_active"), mem.get("facts_confirmed"))))
    check(mem.get("not_recorded") == []
          and "scope_id" in str(mem.get("not_recorded_means") or ""),
          "not_recorded пуст: review_state и scope_id есть в модели",
          str(mem.get("not_recorded")))
    check(mem.get("values_logged") is False, "values_logged=false")

    print("3. Без таблицы fact: снимок None, сводка не падает")
    control2 = Control("nomem")
    tel2 = Telemetry(control2, tool="selftest", agent="Probe")
    tel2.record(rec("fact_recall", found=True, fact_count=1, ms=5.0))
    mem2 = tel2.summary().get("memory") or {}
    check(mem2.get("ttl_classes") is None and mem2.get("facts_active") is None,
          "нет таблицы fact → ttl_classes/facts_active = None", str(mem2.get("ttl_classes")))
    check(mem2.get("calls") == 1, "сводка без fact работает", str(mem2.get("calls")))

    print("4. Старая база без колонок памяти")
    old_path = TMP / "old.sqlite"
    old_conn = sqlite3.connect(str(old_path))
    old_conn.row_factory = sqlite3.Row
    old_conn.execute(
        "CREATE TABLE usage_call (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " session_id TEXT, ts REAL, op TEXT, rev_id TEXT, capability TEXT,"
        " duration_ms REAL, found INTEGER, fact_count INTEGER,"
        " facts_with_span INTEGER, result_chars INTEGER, est_tokens INTEGER,"
        " replaces INTEGER, error TEXT, tool TEXT, arg_hash TEXT, arg_digest TEXT)")
    old_conn.execute(
        "INSERT INTO usage_call(session_id, ts, op, duration_ms, found,"
        " fact_count, error) VALUES('s', 1.0, 'fact_recall', 5.0, 1, 1, NULL)")
    old_conn.commit()
    from ragraf.telemetry import memory_summary
    old_mem = memory_summary(old_conn)
    check(old_mem.get("calls") == 1 and old_mem.get("refused_by_code") == {}
          and old_mem.get("expired_hidden_total") is None,
          "старая база: колонок нет — calls=1, {} и None («не измерялось»), не исключение",
          str((old_mem.get("calls"), old_mem.get("refused_by_code"),
               old_mem.get("expired_hidden_total"))))

    print("5. Миграция идемпотентна: второй Telemetry на той же базе")
    tel_again = Telemetry(control, tool="selftest", agent="Probe")
    check(tel_again.summary()["memory"]["calls"] == 7,
          "второй Telemetry видит те же 7 записей", str(tel_again.summary()["memory"]["calls"]))

    print()
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
