#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Временное направление в выдаче фактов: date-swap (temporal-direction-rerank).

Карточка 14j (arXiv:2612.30091): date-swap тест — даты переставлены при тех
же кандидатах и вопросе; проверяется, различает ли выдача «что сейчас» и
«что раньше». Песочница в памяти (`FactStore`), живое состояние не трогается:
факт v1 (t0) заменяется фактом v2 (t1); затем проверяются ответы на вопросы
«как сейчас» (`recall`), «как было на момент t0/t1» (`asof`) и «что было
раньше» (`history`/`timeline`), а также swap-тест: подменённая дата меняет
ответ в нужную сторону.

Код возврата 0 — даты различаются во всех проверках.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.facts import FactStore  # noqa: E402

T0 = 1700000000.0
T1 = 1700100000.0


def _values(block: dict, key: str = "facts") -> list[str]:
    return [str(f.get("value")) for f in (block.get(key) or [])]


def run_case() -> dict:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    fid = store.store(subject="server", predicate="version", value="1.0",
                      source_kind="stated", source_ref="doc1.md", author="m",
                      stated_at=T0, now=T0)["fact_id"]
    store.supersede(fact_id=fid, value="2.0", reason="обновление", now=T1)
    now = T1 + 10

    checks: list[dict] = []

    def check(name: str, got: list[str], want: str) -> None:
        checks.append({"name": name, "got": got, "want": want,
                       "ok": got == [want]})

    # «Что сейчас» — только актуальная версия.
    check("now", _values(store.recall(query="server", now=now)), "2.0")
    # «Что раньше» — версия на момент t0+1 и t1+1 (date-swap на одной оси).
    check("asof_t0", _values(store.asof(at=T0 + 1, subject="server")), "1.0")
    check("asof_t1", _values(store.asof(at=T1 + 1, subject="server")), "2.0")
    # Swap дат: t1 как «раньше» и t0 как «раньше» дают разные версии.
    swapped = _values(store.asof(at=T1 - 1, subject="server"))
    check("swap_t1_minus_1", swapped, "1.0")
    # История: прежняя версия с superseded_by, активная версия названа.
    hist = store.history(fact_id=fid)
    versions = [str(row.get("value") or "") for row in (hist.get("versions") or [])]
    superseded_by = [str(row.get("superseded_by") or "")
                     for row in (hist.get("versions") or [])]
    checks.append({"name": "history",
                   "got": versions, "want": ["1.0"],
                   "ok": versions == ["1.0"] and "v2" in (superseded_by[0] if superseded_by else "")})
    checks.append({"name": "history_active_version",
                   "got": [str(hist.get("active_version"))], "want": ["2"],
                   "ok": str(hist.get("active_version")) == "2"})
    # Timeline: интервалы без догадок (активная — valid_to=None).
    tl = store.timeline(fact_id=fid)
    intervals = sorted(str(row.get("value") or "")
                       for row in (tl.get("intervals") or []))
    checks.append({"name": "timeline_versions", "got": intervals,
                   "want": ["1.0", "2.0"], "ok": intervals == ["1.0", "2.0"]})
    return {"fact_id": fid, "checks": checks,
            "passed": sum(1 for c in checks if c["ok"]), "total": len(checks)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=".work/bench-temporal-direction-2026-12-29.json")
    args = ap.parse_args(argv)
    data = run_case()
    payload = {"card": "temporal-direction-rerank", "date": "2026-12-29",
               "corpus": "fact-layer sandbox (in-memory)", **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    for c in data["checks"]:
        mark = "OK " if c["ok"] else "FAIL"
        print(f"  [{mark}] {c['name']}: got={c['got']} want={c['want']}")
    print(f"[temporal-direction] {data['passed']}/{data['total']} проверок")
    print(f"JSON: {out}")
    return 0 if data["passed"] == data["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
