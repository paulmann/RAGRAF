"""Проверка: fact_count ≠ найденный факт; span_ratio; компактный repo_map; p95.

Дефект замера A/B MD.Viewer.Windows: index_status отдавал 29 fact_count
дважды, task_stats — 8/10/10 фактов без span; 183 «факта»/43 span, hit_rate
74,2 % по fact_count>0 (рос от диагностики). repo_map — 65 фактов / 11 span.
p95 для 31 вызова в отчёте — 1180.777, nearest-rank даёт 7033.479.

Проверяется:
  1. Telemetry.summary: retrieval_facts / retrieval_facts_with_span /
     diagnostic_items / span_ratio; hit_rate по retrieval-вызовам и только по
     фактам со ссылкой; диагностические вызовы hit_rate не меняют;
  2. p95_ms — nearest-rank (реальное наблюдение), метод назван;
  3. feedback + analytics: раздельные поля и span_ratio в JSON и отчёте;
  4. repo_map detail="compact": без top/центральности, все факты со ссылкой;
     normal по-прежнему с top и path у символов.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-facts-span-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import analytics, feedback  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade, summarize_result  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402
from ragraf.telemetry import (  # noqa: E402
    CallRecord, Telemetry, percentile_nearest_rank,
)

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


def rec(op: str, facts: int, spans: int, ms: float = 5.0) -> CallRecord:
    return CallRecord(op=op, rev_id="rev-1", capability="full", duration_ms=ms,
                      found=facts > 0, fact_count=facts, facts_with_span=spans,
                      result_chars=100, error=None, tool="selftest",
                      arg_hash="", arg_digest="")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_facts_span_"))
    try:
        print("=" * 78)
        print("1. RETRIEVAL_FACTS vs DIAGNOSTIC_ITEMS; HIT_RATE НЕ РАСТЁТ ОТ ДИАГНОСТИКИ")
        print("=" * 78)
        db = tmp / "ctl.sqlite"
        ctrl = ControlStore.__new__(ControlStore)
        ctrl.cfg = load_config(REPO / "config" / "ragraf.yaml")
        ctrl.conn = sqlite3.connect(str(db))
        ctrl.conn.row_factory = sqlite3.Row
        tel = Telemetry(ctrl, tool="selftest", agent="AutoClaw",
                        agent_kind="autoclaw", task="t-span")
        tel.record(rec("search", 10, 5, 10.0))
        tel.record(rec("search", 6, 0, 20.0))     # факт без ссылки
        tel.record(rec("search", 0, 0, 30.0))     # промах
        tel.record(rec("code", 4, 4, 40.0))
        tel.record(rec("index_status", 29, 0, 2.0))
        tel.record(rec("task_stats", 10, 0, 3.0))
        tel.record(rec("usage", 3, 3, 1.0))
        s = tel.summary()
        check(s.get("retrieval_calls") == 4, "retrieval_calls=4", str(s.get("retrieval_calls")))
        check(s.get("diagnostic_calls") == 3, "diagnostic_calls=3", str(s.get("diagnostic_calls")))
        check(s.get("retrieval_facts") == 20, "retrieval_facts = 10+6+0+4 = 20",
              str(s.get("retrieval_facts")))
        check(s.get("retrieval_facts_with_span") == 9,
              "retrieval_facts_with_span = 5+4 = 9", str(s.get("retrieval_facts_with_span")))
        check(s.get("diagnostic_items") == 42, "diagnostic_items = 29+10+3 = 42",
              str(s.get("diagnostic_items")))
        check(abs(float(s.get("span_ratio") or 0) - 9 / 20) < 1e-3,
              "span_ratio = 9/20 = 0.45", str(s.get("span_ratio")))
        check(abs(float(s.get("hit_rate") or 0) - 0.5) < 1e-3,
              "hit_rate = 2 из 4 retrieval-вызовов (search 10/5 и code) = 0.5",
              str(s.get("hit_rate")))
        check(int(s.get("calls_with_facts") or 0) == 2,
              "calls_with_facts считает только факты со ссылкой", str(s.get("calls_with_facts")))
        check(int(s.get("calls_with_any_fact") or 0) == 3,
              "calls_with_any_fact (старое «хоть какой факт») = 3",
              str(s.get("calls_with_any_fact")))
        # Приманка: добавляем много диагностики — hit_rate и span_ratio те же.
        for _ in range(10):
            tel.record(rec("index_status", 29, 0, 1.0))
            tel.record(rec("task_stats", 10, 0, 1.0))
        s2 = tel.summary()
        check(s2.get("hit_rate") == s.get("hit_rate")
              and s2.get("span_ratio") == s.get("span_ratio")
              and s2.get("retrieval_facts") == s.get("retrieval_facts"),
              "диагностика не меняет hit_rate / span_ratio / retrieval_facts",
              f"{s2.get('hit_rate')} vs {s.get('hit_rate')}")
        check(int(s2.get("diagnostic_items") or 0) > int(s.get("diagnostic_items") or 0),
              "а растёт только diagnostic_items",
              f"{s.get('diagnostic_items')} -> {s2.get('diagnostic_items')}")

        print("\n" + "=" * 78)
        print("2. p95: NEAREST-RANK (РЕАЛЬНОЕ НАБЛЮДЕНИЕ)")
        print("=" * 78)
        vals = [1.0] * 28 + [100.0, 200.0, 7033.0]
        check(percentile_nearest_rank(vals, 0.95) == 200.0,
              "nearest-rank p95 для 31 значения = 200 (30-е наблюдение)",
              str(percentile_nearest_rank(vals, 0.95)))
        # Новый журнал: те же 31 длительность, только чтение.
        db2 = tmp / "p95.sqlite"
        ctrl2 = ControlStore.__new__(ControlStore)
        ctrl2.cfg = load_config(REPO / "config" / "ragraf.yaml")
        ctrl2.conn = sqlite3.connect(str(db2))
        ctrl2.conn.row_factory = sqlite3.Row
        t2 = Telemetry(ctrl2, tool="selftest", agent="Probe", task="p95")
        for v in vals:
            t2.record(rec("search", 1, 1, v))
        sp = t2.summary()
        check(sp.get("p95_ms") == 200.0,
              "Telemetry.summary.p95_ms = 200.0 (nearest-rank, не интерполяция)",
              str(sp.get("p95_ms")))
        check(sp.get("p95_ms") in vals,
              "p95 — одно из реальных наблюдений", str(sp.get("p95_ms")))
        check("nearest-rank" in str(sp.get("p95_ms_method") or ""),
              "метод p95 назван", str(sp.get("p95_ms_method")))
        check(sp.get("max_ms") == 7033.0 and sp.get("median_ms") == 1.0,
              "max/median названы", f"{sp.get('max_ms')} / {sp.get('median_ms')}")

        print("\n" + "=" * 78)
        print("3. FEEDBACK И ANALYTICS: РАЗДЕЛЬНЫЕ ПОЛЯ И SPAN_RATIO")
        print("=" * 78)
        ctrl.conn.close()
        ctrl2.conn.close()
        corpus_dir = tmp / "corpus"
        (corpus_dir / ".ragraf").mkdir(parents=True)
        shutil.copy2(db, corpus_dir / ".ragraf" / "control.sqlite")
        ns = types.SimpleNamespace(
            ragraf_dir=corpus_dir / ".ragraf",
            control_db=corpus_dir / ".ragraf" / "control.sqlite",
            project="probe", root=corpus_dir)
        payload = feedback.collect(ns, days=3650)
        check(payload.get("retrieval_facts") == 20
              and payload.get("diagnostic_items") == 432,
              "feedback: retrieval_facts=20, diagnostic_items=432 (после приманки)",
              f"{payload.get('retrieval_facts')} / {payload.get('diagnostic_items')}")
        check(abs(float(payload.get("span_ratio") or 0) - 0.45) < 1e-3,
              "feedback: span_ratio=0.45", str(payload.get("span_ratio")))
        check(abs(float(payload.get("hit_rate") or 0) - 0.5) < 1e-3,
              "feedback: hit_rate=0.5 (без диагностики)", str(payload.get("hit_rate")))
        text = feedback.render(payload)
        check("retrieval_facts" in text and "diagnostic_items" in text
              and "span_ratio" in text,
              "render называет retrieval_facts/diagnostic_items/span_ratio")
        exp = analytics.export_payload(payload)
        val = exp.get("value") or {}
        check(val.get("retrieval_facts") == 20 and val.get("diagnostic_items") == 432
              and abs(float(val.get("span_ratio") or 0) - 0.45) < 1e-3,
              "analytics.value несёт retrieval/diagnostic/span_ratio", str(val)[:180])

        print("\n" + "=" * 78)
        print("4. REPO_MAP detail=compact: БЕЗ ШУМА, ВСЕ ФАКТЫ СО ССЫЛКОЙ")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(5):
            (proj / "src" / f"m{i}.php").write_text(
                PHP % {"i": i} + f"function extra_{i}() {{ return {i}; }}\n",
                encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(proj, project="repomap",
                                    config_path=proj / "repomap.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус для repo_map собран", str(rep.notes))
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            compact = fc.op_repo_map(budget_tokens=2000, detail="compact")
            normal = fc.op_repo_map(budget_tokens=2000, detail="normal")
            bad = fc.op_repo_map(budget_tokens=2000, detail="nope")
        finally:
            fc.close()
        res_c = compact.get("result") or {}
        check(res_c.get("compact") is True and res_c.get("detail") == "compact",
              "compact помечен в результате", str(res_c.get("detail")))
        files_c = res_c.get("files") or []
        check(bool(files_c) and all("top" not in f for f in files_c),
              "compact: у файлов нет top", str([list(f) for f in files_c[:1]]))
        check("top_centrality" not in res_c,
              "compact: нет top_centrality", str(list(res_c)[:12]))
        cf, cs, _ = summarize_result(compact)
        check(cf > 0 and cs == cf,
              "compact: все факты со ссылкой (span == facts)", f"{cs}/{cf}")
        res_n = normal.get("result") or {}
        nf, ns_, _ = summarize_result(normal)
        check(ns_ == nf and nf >= cf,
              "normal: все факты со ссылкой и их не меньше", f"{ns_}/{nf}")
        check(normal.get("found") is True and bad.get("found") is False,
              "неизвестный detail отвергнут", str(bad.get("error")))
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
