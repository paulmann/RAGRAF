# -*- coding: utf-8 -*-
"""Замер двух классов ошибок отзыва фактов (revocation-residue-facts).

    python tools/measure_fact_revocation.py [--json] [--out ФАЙЛ]

Песочница в памяти (живое состояние не трогается): строится слой фактов с
выводами консолидации, затем выполняются отзывы оснований (forget/reject) и
стирание (fact_erase); считаются два класса ошибок:

* **over-redaction** — вывод, подтверждённый другим живым основанием, пропал
  (стал rejected/hidden) после отзыва одного основания;
* **over-retention** — после отзыва/стирания источника остались выведенные
  из него записи: активный вывод без живого основания, рёбра fact_edge
  стёртого факта (включая ссылки версий `:vN`), строки fact_basis, история.

Замер ДО исправления (29.12.2026, до правки facts.py): over_redaction = 1
(вывод [b1,b2] отвергнут после forget b1), рёбер fact_edge после fact_erase =
5 (не удалялись). После исправления оба класса = 0.

Код возврата 0 — классы нулевые; 1 — есть находка.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from ragraf.facts import FactStore  # noqa: E402

#: Замер до исправления (probe 29.12.2026): для сравнения «до/после».
BEFORE_FIX = {"over_redaction": 1, "edge_residue_erase": 5, "active_derived_kept": 0}


def _edges(conn: sqlite3.Connection, fid: str) -> int:
    return int(conn.execute(
        "SELECT COUNT(*) FROM fact_edge WHERE src_fact_id = ? OR dst_fact_id = ?"
        " OR src_fact_id LIKE ? OR dst_fact_id LIKE ?",
        (fid, fid, fid + ":v%", fid + ":v%")).fetchone()[0])


def measure() -> dict:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None))

    def fact(subject: str, predicate: str, value: str, ref: str) -> str:
        return store.store(subject=subject, predicate=predicate, value=value,
                           source_kind="stated", source_ref=ref, author="m")["fact_id"]

    def derive(subject: str, predicate: str, value: str, bases: list[str]) -> str:
        res = store.consolidate(candidates=[{"subject": subject, "predicate": predicate,
                                             "value": value, "because_of": bases}],
                                dry_run=False)
        fid = res["created"][0]
        store.approve(fact_id=fid)
        return fid

    b1 = fact("server", "runs", "nginx", "doc1.md")
    b2 = fact("server", "port", "8080", "doc2.md")
    d2 = derive("server", "stack", "nginx:8080", [b1, b2])
    forgot = store.forget(fact_id=b1, reason="источник 1")
    state_two = str(conn.execute("SELECT review_state FROM fact WHERE fact_id = ?",
                                 (d2,)).fetchone()[0])
    kept_ids = [item.get("fact_id") for item in forgot.get("kept_dependents") or []]
    over_redaction = 0 if (state_two == "active" and d2 in kept_ids) else 1
    active_kept = 1 if state_two == "active" else 0

    b3 = fact("db", "engine", "sqlite", "doc3.md")
    b4 = fact("db", "mode", "wal", "doc4.md")
    d3 = derive("db", "summary", "sqlite wal", [b3])
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO fact_edge(scope_id, src_fact_id, dst_fact_id, kind,"
            " provenance, created_at) VALUES('default', ?, ?, 'supports', 'probe', 0)",
            (b4, b3 + ":v1"))
    edges_before = _edges(conn, b3)
    erased = store.erase(fact_id=b3, reason="источник 3", confirm=True,
                         backup_dir=pathlib.Path(tempfile.mkdtemp(
                             prefix="ragraf-measure-revocation-")))
    edge_residue = _edges(conn, b3)
    history_residue = int(conn.execute(
        "SELECT COUNT(*) FROM fact_history WHERE fact_id = ?", (b3,)).fetchone()[0])
    basis_residue = int(conn.execute(
        "SELECT COUNT(*) FROM fact_basis WHERE base_fact_id = ?", (b3,)).fetchone()[0])
    derived_active = int(conn.execute(
        "SELECT COUNT(*) FROM fact WHERE fact_id = ? AND review_state = 'active'",
        (d3,)).fetchone()[0])
    over_retention = 0 if (edge_residue == 0 and history_residue == 0
                           and basis_residue == 0 and derived_active == 0) else 1

    b5 = fact("cache", "size", "128", "doc5.md")
    b6 = fact("cache", "kind", "lru", "doc6.md")
    d4 = derive("cache", "policy", "lru 128", [b5, b6])
    store.erase(fact_id=d4, reason="вывод устарел", confirm=True,
                backup_dir=pathlib.Path(tempfile.mkdtemp(
                    prefix="ragraf-measure-revocation-")))
    live_bases = [str(r[0]) for r in conn.execute(
        "SELECT review_state FROM fact WHERE fact_id IN (?,?) ORDER BY fact_id",
        (b5, b6)).fetchall() if str(r[0]) == "active"]

    return {
        "scenarios": {
            "two_bases_one_forget": {
                "over_redaction": over_redaction,
                "derived_state": state_two,
                "kept_dependents": kept_ids,
                "active_kept": active_kept,
                "basis_removed": int(forgot.get("basis_removed") or 0),
            },
            "erase_with_derived": {
                "edges_before": edges_before,
                "edges_removed": int(erased.get("edges_removed") or 0),
                "edge_residue": edge_residue,
                "history_residue": history_residue,
                "basis_residue": basis_residue,
                "derived_active": derived_active,
                "basis_removed": int(erased.get("basis_removed") or 0),
            },
            "erase_derived_live_bases": {
                "active_bases_after": len(live_bases),
                "revoked_dependents": list(erased.get("revoked_dependents") or []),
            },
        },
        "over_redaction": over_redaction,
        "over_retention": over_retention,
        "before_fix_29_12_2026": dict(BEFORE_FIX),
    }


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    as_json = "--json" in args
    out = ""
    if "--out" in args:
        idx = args.index("--out")
        out = args[idx + 1] if idx + 1 < len(args) else ""
    data = measure()
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if out:
        pathlib.Path(out).write_text(text + "\n", encoding="utf-8", newline="\n")
    if as_json:
        print(text)
    else:
        sc = data["scenarios"]
        print("revocation-residue-facts: замер классов ошибок отзыва (песочница)")
        print(f"  over-redaction (вывод с живым основанием пропал) : {data['over_redaction']}")
        print(f"  over-retention (остатки после fact_erase)       : {data['over_retention']}")
        print(f"  два основания, forget одного: вывод {sc['two_bases_one_forget']['derived_state']},"
              f" kept={len(sc['two_bases_one_forget']['kept_dependents'])},"
              f" basis_removed={sc['two_bases_one_forget']['basis_removed']}")
        print(f"  fact_erase: рёбер было {sc['erase_with_derived']['edges_before']},"
              f" снято {sc['erase_with_derived']['edges_removed']},"
              f" остаток {sc['erase_with_derived']['edge_residue']},"
              f" история {sc['erase_with_derived']['history_residue']},"
              f" fact_basis {sc['erase_with_derived']['basis_residue']},"
              f" активных выводов {sc['erase_with_derived']['derived_active']}")
        print(f"  стирание вывода: живых оснований осталось"
              f" {sc['erase_derived_live_bases']['active_bases_after']}")
        print(f"  до исправления (29.12.2026): over_redaction"
              f" {data['before_fix_29_12_2026']['over_redaction']},"
              f" рёбер после erase {data['before_fix_29_12_2026']['edge_residue_erase']}")
    return 0 if (data["over_redaction"] == 0 and data["over_retention"] == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
