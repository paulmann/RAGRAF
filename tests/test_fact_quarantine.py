"""Карантин фактов: review_state, recall include_pending, approve/reject."""
from __future__ import annotations

import pathlib
import sqlite3
import sys
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf.facts import FactError, FactStore  # noqa: E402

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
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    stated = store.store(subject="s", predicate="p", value="v1",
                         source_kind="stated", source_ref="doc.md", author="a")
    check(stated["review_state"] == "active", "stated с источником сразу active")
    inferred = store.store(subject="s2", predicate="p", value="v2",
                           source_kind="derived", confidence=0.5)
    check(inferred["review_state"] == "pending", "derived попадает в pending")
    legacy = store.store(subject="s3", predicate="p", value="v3")
    check(legacy["review_state"] == "active",
          "legacy-вызов без source_kind остаётся active (совместимость)")
    system = store.store(subject="s4", predicate="p", value="v4",
                         namespace="system", source_kind="system",
                         confidence=0.5)
    check(system["review_state"] == "pending", "system без источника pending")
    r = store.recall()
    ids = {f["fact_id"] for f in r["facts"]}
    check(ids == {stated["fact_id"], legacy["fact_id"]},
          "recall скрывает pending", str(ids))
    check(r["pending_hidden"] == 2, "pending_hidden считает скрытых", str(r))
    ra = store.recall(include_pending=True)
    check(len(ra["facts"]) == 4 and ra.get("pending_hidden", 0) == 0,
          "include_pending показывает кандидатов")
    ap = store.approve(fact_id=inferred["fact_id"])
    check(ap["review_state"] == "active", "fact_approve переводит в active")
    check(any(v["action"] == "approved" for v in store.history(fact_id=inferred["fact_id"])["versions"]),
          "решение approve в истории")
    rj = store.reject(fact_id=legacy["fact_id"], reason="ошибка")
    check(rj["review_state"] == "rejected", "fact_reject переводит в rejected")
    check(all(f["fact_id"] != legacy["fact_id"] for f in store.recall(include_pending=True)["facts"]),
          "rejected не отдаётся даже с include_pending")
    try:
        store.reject(fact_id=stated["fact_id"], reason="")
        check(False, "reject без причины отказ")
    except FactError as exc:
        check(exc.code == "reason_required", "reject без причины — reason_required")
    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
