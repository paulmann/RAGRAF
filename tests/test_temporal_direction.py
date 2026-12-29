"""Временное направление в фактах: date-swap (temporal-direction-rerank).

Запуск: python tests/test_temporal_direction.py

Что проверяется (песочница FactStore в памяти):
  1. store v1 @t0 → supersede v2 @t1: recall(now) даёт только 2.0.
  2. asof(t0+1) даёт 1.0, asof(t1+1) даёт 2.0 — дата переключает версию
     (date-swap): asof(t1-1) снова 1.0.
  3. history: прежняя версия 1.0 с superseded_by на v2, active_version = 2.
  4. timeline: интервалы 1.0 и 2.0.
  5. `run_case` отдаёт 7 проверок, все прошли.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sqlite3
import sys
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location(
    "measure_temporal_direction",
    str(REPO / "tools" / "measure_temporal_direction.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

from ragraf.facts import FactStore  # noqa: E402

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
    print("\n=== 1. run_case: date-swap на слое фактов ===")
    data = M.run_case()
    check(data["total"] == 7, "7 проверок в стенде", str(data["total"]))
    check(data["passed"] == data["total"], "все 7 проверок прошли",
          str([c for c in data["checks"] if not c["ok"]]))
    names = {c["name"]: c for c in data["checks"]}
    check(names["now"]["got"] == ["2.0"], "«сейчас» — активная версия 2.0")
    check(names["asof_t0"]["got"] == ["1.0"], "asof(t0+1) — прежняя 1.0")
    check(names["asof_t1"]["got"] == ["2.0"], "asof(t1+1) — новая 2.0")
    check(names["swap_t1_minus_1"]["got"] == ["1.0"], "swap: t1-1 — снова 1.0")
    check(names["history"]["got"] == ["1.0"], "history: прежняя версия 1.0")
    check(names["history_active_version"]["got"] == ["2"], "history: активная 2")
    check(names["timeline_versions"]["got"] == ["1.0", "2.0"],
          "timeline: оба интервала")

    print("\n=== 2. Прямая проверка FactStore: recall/asof/history ===")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    fid = store.store(subject="db", predicate="engine", value="sqlite",
                      source_kind="stated", source_ref="doc.md",
                      author="t", stated_at=M.T0, now=M.T0)["fact_id"]
    store.supersede(fact_id=fid, value="postgres", reason="переход", now=M.T1)
    rec = store.recall(query="db", now=M.T1 + 5)
    check([f["value"] for f in rec.get("facts") or []] == ["postgres"],
          "recall: новая версия")
    old = store.asof(at=M.T0 + 1, subject="db")
    check([f["value"] for f in old.get("facts") or []] == ["sqlite"],
          "asof: старая версия на t0")
    hist = store.history(fact_id=fid)
    check(str(hist.get("active_version")) == "2", "history: активная версия 2")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
