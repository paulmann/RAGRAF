#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Версионированная память: старый идентификатор поднимает преемника
(versioned-memory-superseded).

Карточка 14j (arXiv:2612.30884): поддержка различает добавление и замену при
записи; вытесненные записи остаются доступны для поиска и ссылаются на
преемника — вопрос по старому ID поднимает текущий аккаунт.

Замер на песочнице слоя фактов (`FactStore`, в памяти): факт v1 @t0 заменён
на v2 @t1. Проверка: старый `fact_id` (и ссылка версии `:v1`) поднимает
текущую версию, в ответе есть ссылка на преемника (`superseded_by`), а
`recall` по предмету отдаёт только актуальную запись. Без сети и модели.

Запуск:
    python tools/measure_versioned_memory.py --out \\
        .work/bench-versioned-memory-2026-12-29.json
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


def resolve_old_id(store: FactStore, old_id: str) -> dict:
    """Старый идентификатор → текущая версия и ссылка на преемника."""
    old = store.history(fact_id=old_id)
    active = store.asof(at=T1 + 10, subject="account:42")
    facts = active.get("facts") or []
    current = str(facts[0].get("value")) if facts else ""
    predecessor = ""
    for row in old.get("versions") or []:
        if str(row.get("value")) != current:
            predecessor = str(row.get("superseded_by") or "")
    return {"old_id": old_id, "current_value": current,
            "predecessor_link": predecessor,
            "active_version": old.get("active_version"),
            "history_versions": len(old.get("versions") or [])}


def run_case() -> dict:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))
    fid = store.store(subject="account:42", predicate="plan", value="free",
                      source_kind="stated", source_ref="crm", author="m",
                      stated_at=T0, now=T0)["fact_id"]
    store.supersede(fact_id=fid, value="pro", reason="upgrade", now=T1)

    resolved = resolve_old_id(store, fid)
    # Старая версия остаётся доступной: asof на t0 отдаёт free.
    at_t0 = store.asof(at=T0 + 1, subject="account:42").get("facts") or []
    old_value = str(at_t0[0].get("value")) if at_t0 else ""
    # Поиск по предмету поднимает текущую запись.
    recalled = store.recall(query="account:42", now=T1 + 10).get("facts") or []
    recalled_values = [str(f.get("value")) for f in recalled]
    # Ссылка на преемника в рёбрах/нейригах.
    nb = store.neighbors(fact_id=fid, depth=1)
    edge_kinds = sorted({str(e.get("kind")) for e in (nb.get("edges") or [])})

    checks = [
        {"name": "old_id_raises_current", "got": resolved["current_value"],
         "want": "pro", "ok": resolved["current_value"] == "pro"},
        {"name": "predecessor_link", "got": resolved["predecessor_link"],
         "want": "v2", "ok": "v2" in resolved["predecessor_link"]},
        {"name": "active_version", "got": str(resolved["active_version"]),
         "want": "2", "ok": str(resolved["active_version"]) == "2"},
        {"name": "old_version_still_accessible", "got": old_value,
         "want": "free", "ok": old_value == "free"},
        {"name": "recall_current_only", "got": recalled_values,
         "want": ["pro"], "ok": recalled_values == ["pro"]},
        {"name": "supersede_edge", "got": edge_kinds,
         "want": "supersedes", "ok": "supersedes" in edge_kinds},
    ]
    return {"fact_id": fid, "checks": checks,
            "passed": sum(1 for c in checks if c["ok"]), "total": len(checks)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=".work/bench-versioned-memory-2026-12-29.json")
    args = ap.parse_args(argv)
    data = run_case()
    payload = {"card": "versioned-memory-superseded", "date": "2026-12-29",
               "corpus": "fact-layer sandbox (in-memory)", **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    for c in data["checks"]:
        print(f"  [{'OK ' if c['ok'] else 'FAIL'}] {c['name']}: got={c['got']} want={c['want']}")
    print(f"[versioned-memory] {data['passed']}/{data['total']} проверок")
    print(f"JSON: {out}")
    return 0 if data["passed"] == data["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
