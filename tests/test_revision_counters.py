"""Проверка: счётчики ревизии — один источник и одни определения.

Дефект замера A/B MD.Viewer.Windows: журнал rev-0001 — nodes=2242,
edges=13304; rev_history rev-0001 — 2906/13116; snapshot rev-0005 —
coverage.edges_stated+derived=14947 против edge_kinds.total=14802.

Проверяется:
  1. после индексации: отчёт индексатора (report.files/nodes/edges) ==
     rev_history == таблицы file/node/edge == coverage symbols/edges/
     edges_stated/edges_derived; edges_stated+edges_derived == edges;
     revision_counter_check.ok=True;
  2. приманка: испорченное coverage.edges_stated ловится — counter_check
     называет расхождение, index_status кладёт предупреждение в limits и
     quality.problems, CLI check печатает «счётчики ревизии расходятся»;
  3. CLI check на здоровой ревизии печатает «счётчики ревизии: … совпадают».
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-counters-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import store  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer, revision_counter_check  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402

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


PHP = """<?php
function step_%(i)d($x) {
    return $x * %(i)d;
}
"""

CSS = ".dup { color: red; }\n.other { color: blue; }\n"


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_counters_"))
    try:
        print("=" * 78)
        print("1. ОДИН ИСТОЧНИК: ОТЧЁТ = REV_HISTORY = ТАБЛИЦЫ = COVERAGE")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(4):
            (proj / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        for i in range(2):
            (proj / "styles").mkdir(exist_ok=True)
            (proj / "styles" / f"s{i}.css").write_text(CSS, encoding="utf-8",
                                                       newline="\n")
        cfg_path, _ = create_config(proj, project="countcheck",
                                    config_path=proj / "countcheck.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус собран", str(rep.notes))
        ctrl = ControlStore(cfg)
        try:
            row = ctrl.conn.execute(
                "SELECT files, nodes, edges FROM rev_history WHERE rev_id = ?",
                (rep.rev_id,)).fetchone()
            hist = {"files": int(row["files"]), "nodes": int(row["nodes"]),
                    "edges": int(row["edges"])}
        finally:
            ctrl.conn.close()
        g = store.connect(cfg.graph_db, readonly=True)
        try:
            def one(sql):
                return int(g.execute(sql, (rep.rev_id,)).fetchone()[0])
            tbl = {
                "files": one("SELECT COUNT(DISTINCT path) FROM file WHERE rev_id = ?"),
                "nodes": one("SELECT COUNT(*) FROM node WHERE rev_id = ?"),
                "edges": one("SELECT COUNT(*) FROM edge WHERE rev_id = ?"),
                "stated": one("SELECT COUNT(*) FROM edge WHERE rev_id = ?"
                              " AND provenance = 'stated'"),
                "derived": one("SELECT COUNT(*) FROM edge WHERE rev_id = ?"
                               " AND provenance = 'derived'"),
            }
            cov = {str(r[0]): int(r[1]) for r in g.execute(
                "SELECT metric, value FROM coverage WHERE rev_id = ?",
                (rep.rev_id,)).fetchall() if r[0] in
                ("symbols", "edges", "edges_stated", "edges_derived")}
        finally:
            g.close()
        rep_counts = {"files": rep.files, "nodes": rep.nodes, "edges": rep.edges}
        check(rep_counts == hist, "отчёт индексатора == rev_history",
              f"{rep_counts} vs {hist}")
        check(hist["files"] == tbl["files"] and hist["nodes"] == tbl["nodes"]
              and hist["edges"] == tbl["edges"],
              "rev_history == таблицы file/node/edge", f"{hist} vs {tbl}")
        check(cov.get("symbols") == tbl["nodes"] and cov.get("edges") == tbl["edges"],
              "coverage.symbols/edges == таблицы", f"{cov} vs {tbl}")
        check(cov.get("edges_stated") == tbl["stated"]
              and cov.get("edges_derived") == tbl["derived"],
              "coverage.edges_stated/derived == таблицы (provenance)",
              f"{cov} vs {tbl}")
        check(cov.get("edges_stated", 0) + cov.get("edges_derived", 0)
              == cov.get("edges", -1),
              "coverage.edges_stated + edges_derived == coverage.edges", str(cov))
        check(hist["nodes"] == rep.nodes and hist["edges"] == rep.edges,
              "журнал и rev_history совпадают (2242/13304-подобного расхождения нет)")
        cc = revision_counter_check(
            store.connect(cfg.graph_db, readonly=True),
            store.connect(cfg.control_db, readonly=True), rep.rev_id)
        check(cc.get("ok") is True, "revision_counter_check.ok=True", str(cc.get("problems")))
        check("sources" in cc and "journal" in cc["sources"],
              "источники названы в результате проверки", str(list(cc.get("sources") or {})))

        print("\n" + "=" * 78)
        print("2. ПРИМАНКА: ИСПОРЧЕННОЕ COVERAGE ЛОВИТСЯ")
        print("=" * 78)
        g = store.connect(cfg.graph_db)
        g.execute("UPDATE coverage SET value = 999 WHERE rev_id = ?"
                  " AND metric = 'edges_stated'", (rep.rev_id,))
        g.commit()
        g.close()
        g2 = store.connect(cfg.graph_db, readonly=True)
        c2 = store.connect(cfg.control_db, readonly=True)
        try:
            bad = revision_counter_check(g2, c2, rep.rev_id)
        finally:
            g2.close()
            c2.close()
        check(bad.get("ok") is False, "расхождение поймано")
        check(any("edges_stated" in p for p in bad.get("problems") or []),
              "проблема называет coverage.edges_stated", str(bad.get("problems")))
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            st = fc.op_index_status()
        finally:
            fc.close()
        res = st.get("result") or {}
        check((res.get("counter_check") or {}).get("ok") is False,
              "index_status.result.counter_check.ok=False")
        lim = " ".join(st.get("limits") or [])
        check("счётчики ревизии расходятся" in lim,
              "index_status.limits предупреждает", lim[:200])
        check((res.get("quality") or {}).get("healthy") is False,
              "quality.healthy=False при расхождении",
              str((res.get("quality") or {}).get("healthy")))
        out = subprocess.run(
            [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg_path),
             "check", "--no-reindex"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180, cwd=str(REPO)).stdout or ""
        check("счётчики ревизии расходятся" in out,
              "CLI check печатает расхождение", out[-200:])

        print("\n" + "=" * 78)
        print("3. ЗДОРОВАЯ РЕВИЗИЯ: CLI check ПОДТВЕРЖДАЕТ СОВПАДЕНИЕ")
        print("=" * 78)
        g = store.connect(cfg.graph_db)
        g.execute("UPDATE coverage SET value = ? WHERE rev_id = ?"
                  " AND metric = 'edges_stated'", (tbl["stated"], rep.rev_id))
        g.commit()
        g.close()
        out2 = subprocess.run(
            [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg_path),
             "check", "--no-reindex"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180, cwd=str(REPO)).stdout or ""
        check("счётчики ревизии:" in out2 and "совпадают" in out2,
              "CLI check называет совпадение", out2[-200:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
