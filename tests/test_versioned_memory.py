"""Версионированная память: старый идентификатор → преемник
(versioned-memory-superseded).

Запуск: python tests/test_versioned_memory.py

Что проверяется (песочница FactStore в памяти):
  1. `run_case`: 6 проверок, все прошли.
  2. Старый идентификатор поднимает текущую версию (plan: free → pro).
  3. Ссылка на преемника (`superseded_by` → `v2`) и active_version = 2.
  4. Старая версия остаётся доступной на t0 (asof), а recall по предмету
     отдаёт только текущую.
  5. Рёбра `supersedes` связывают старую и новую версии.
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
    "measure_versioned_memory",
    str(REPO / "tools" / "measure_versioned_memory.py"))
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
    print("\n=== 1. run_case ===")
    data = M.run_case()
    check(data["total"] == 6, "6 проверок", str(data["total"]))
    check(data["passed"] == data["total"], "все 6 прошли",
          str([c for c in data["checks"] if not c["ok"]]))
    by = {c["name"]: c for c in data["checks"]}
    check(by["old_id_raises_current"]["got"] == "pro",
          "старый id поднимает текущую версию (pro)")
    check("v2" in by["predecessor_link"]["got"], "ссылка на преемника v2")
    check(by["active_version"]["got"] == "2", "active_version = 2")
    check(by["old_version_still_accessible"]["got"] == "free",
          "старая версия доступна на t0")
    check(by["recall_current_only"]["got"] == ["pro"],
          "recall по предмету отдаёт только текущую")
    check(by["supersede_edge"]["got"] == ["supersedes"], "ребро supersedes")

    print("\n=== 2. Прямая проверка FactStore ===")
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    fid = store.store(subject="account:7", predicate="tier", value="basic",
                      source_kind="stated", source_ref="billing",
                      author="t", stated_at=M.T0, now=M.T0)["fact_id"]
    store.supersede(fact_id=fid, value="gold", reason="апгрейд", now=M.T1)
    hist = store.history(fact_id=fid)
    link = [str(r.get("superseded_by") or "")
            for r in (hist.get("versions") or [])]
    check(any("v2" in x for x in link), "history ссылается на v2", str(link))
    cur = store.asof(at=M.T1 + 10, subject="account:7").get("facts") or []
    check([str(f.get("value")) for f in cur] == ["gold"],
          "asof на «сейчас» — gold")
    old = store.asof(at=M.T0 + 1, subject="account:7").get("facts") or []
    check([str(f.get("value")) for f in old] == ["basic"],
          "asof на t0 — basic (старая версия доступна)")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
