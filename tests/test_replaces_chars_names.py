"""Проверка: replaces_candidates_chars и replacing_output_chars — разные числа.

Дефект замера A/B MD.Viewer.Windows: sum(replaces_chars)=1 324 497 (кандидаты)
читалась рядом с replacing-оценкой 23 271 (sum result_chars 17 вызовов с
replaces=1) как измеренная экономия; «517 строк» = 23271/45 выдавалось за
измеренные строки.

Проверяется:
  1. Telemetry.summary: два поля с разными именами, формулами и значениями;
     est_lines_not_read помечен ОЦЕНКОЙ; есть baselines и assumptions;
  2. feedback.collect и render: оба числа названы раздельно, строка со
     «строками» содержит «ОЦЕНКА»; analytics переносит новые поля;
  3. CLI `usage` печатает оба числа с формулами и «НЕ факт экономии».
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-replaces-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import analytics, feedback  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402
from ragraf.telemetry import CallRecord, Telemetry  # noqa: E402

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


def rec(op: str, chars: int, candidates: int) -> CallRecord:
    return CallRecord(op=op, rev_id="rev-1", capability="full", duration_ms=5.0,
                      found=True, fact_count=1, facts_with_span=1,
                      result_chars=chars, error=None, tool="selftest",
                      arg_hash="", arg_digest="", replaces_chars=candidates)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_replaces_"))
    try:
        print("=" * 78)
        print("1. TELEMETRY.SUMMARY: ДВА ИМЕНИ, ДВЕ ФОРМУЛЫ, ОЦЕНКА ПОМЕЧЕНА")
        print("=" * 78)
        db = tmp / "ctl.sqlite"
        ctrl = ControlStore.__new__(ControlStore)
        ctrl.cfg = load_config(REPO / "config" / "ragraf.yaml")
        ctrl.conn = sqlite3.connect(str(db))
        ctrl.conn.row_factory = sqlite3.Row
        tel = Telemetry(ctrl, tool="selftest", agent="AutoClaw",
                        agent_kind="autoclaw", task="t-names")
        tel.record(rec("search", 1200, 5000))   # replaces=1
        tel.record(rec("code", 800, 3000))      # replaces=1
        tel.record(rec("symbol", 400, 9000))    # replaces=1
        tel.record(rec("repo_map", 1000, 7000)) # replaces=0 (не заменяющая)
        s = tel.summary()
        check(int(s.get("replacing_output_chars") or 0) == 2400,
              "replacing_output_chars = SUM(result_chars) заменяющих (2400)",
              str(s.get("replacing_output_chars")))
        check(int(s.get("replaces_candidates_chars") or 0) == 24000,
              "replaces_candidates_chars = SUM(replaces_chars) (24000)",
              str(s.get("replaces_candidates_chars")))
        check(s.get("replacing_output_chars") != s.get("replaces_candidates_chars"),
              "два числа различаются")
        check("SUM(result_chars) WHERE replaces = 1"
              in str(s.get("replacing_output_chars_formula") or ""),
              "формула replacing_output_chars названа",
              str(s.get("replacing_output_chars_formula")))
        check("SUM(replaces_chars)" in str(s.get("replaces_candidates_chars_formula") or "")
              and "НЕ факт экономии" in str(s.get("replaces_candidates_chars_formula") or ""),
              "формула кандидатов называет «НЕ факт экономии»",
              str(s.get("replaces_candidates_chars_formula")))
        check(int(s.get("est_lines_not_read") or 0) == int(2400 / 45),
              "est_lines_not_read = replacing_output_chars / 45",
              str(s.get("est_lines_not_read")))
        check(str(s.get("est_lines_not_read_means") or "").startswith("ОЦЕНКА")
              and s.get("est_lines_not_read_label") == "оценка",
              "est_lines_not_read помечен как ОЦЕНКА",
              str(s.get("est_lines_not_read_means"))[:60])
        check((s.get("baselines") or {}).get("chars_per_line") == 45,
              "baselines называют 45 символов на строку",
              str(s.get("baselines")))
        check(bool(s.get("assumptions")) and len(s["assumptions"]) >= 3,
              "assumptions перечислены", str(s.get("assumptions")))
        check((s.get("field_aliases") or {}).get("result_chars_replacing_reading")
              == "replacing_output_chars",
              "старое имя объявлено алиасом", str(s.get("field_aliases")))
        ops = {r["op"]: r for r in s.get("by_op") or []}
        check(int(ops["repo_map"].get("replaces_candidates_chars") or 0) == 7000,
              "by_op: кандидаты repo_map (не заменяющая) учтены", str(ops["repo_map"]))

        print("\n" + "=" * 78)
        print("2. FEEDBACK: COLLECT, RENDER, ANALYTICS")
        print("=" * 78)
        ctrl.conn.close()
        # feedback.collect открывает ControlStore(cfg) — даём минимальный cfg
        # с каталогом корпуса и базой control.sqlite.
        import types  # noqa: PLC0415

        corpus_dir = tmp / "corpus"
        (corpus_dir / ".ragraf").mkdir(parents=True)
        shutil.copy2(db, corpus_dir / ".ragraf" / "control.sqlite")
        ns = types.SimpleNamespace(
            ragraf_dir=corpus_dir / ".ragraf",
            control_db=corpus_dir / ".ragraf" / "control.sqlite",
            project="probe", root=corpus_dir,
        )
        payload = feedback.collect(ns, days=3650)
        check(int(payload.get("replacing_output_chars") or 0) == 2400,
              "feedback.collect: replacing_output_chars=2400",
              str(payload.get("replacing_output_chars")))
        check(int(payload.get("replaces_candidates_chars") or 0) == 24000,
              "feedback.collect: replaces_candidates_chars=24000",
              str(payload.get("replaces_candidates_chars")))
        check(payload.get("est_lines_not_read_label") == "оценка"
              and "ОЦЕНКА" in str(payload.get("est_lines_not_read_means") or ""),
              "feedback: строки помечены ОЦЕНКОЙ",
              str(payload.get("est_lines_not_read_means"))[:80])
        text = feedback.render(payload)
        check("replacing_output_chars" in text and "replaces_candidates_chars" in text,
              "render называет оба поля по именам")
        lines = text.splitlines()
        est_lines = [ln for ln in lines if "строк" in ln and "не прочитано" in ln]
        check(bool(est_lines) and "ОЦЕНКА" in est_lines[0] and "не измерение" in est_lines[0],
              "строка о строках несёт ОЦЕНКА и «не измерение»",
              str(est_lines[:1]))
        check(any("НЕ факт экономии" in ln for ln in lines),
              "render говорит: кандидаты — НЕ факт экономии")
        exp = analytics.export_payload(payload)
        val = exp.get("value") or {}
        check(int(val.get("replacing_output_chars") or 0) == 2400
              and int(val.get("replaces_candidates_chars") or 0) == 24000,
              "analytics: оба поля в value", str(val)[:160])
        check(val.get("estimated_lines_not_read_is_estimate") is True,
              "analytics: оценка помечена флагом")

        print("\n" + "=" * 78)
        print("3. CLI `usage`: ОБА ЧИСЛА С ФОРМУЛАМИ")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(4):
            (proj / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(proj, project="usagenames",
                                    config_path=proj / "usagenames.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус для CLI usage собран", str(rep.notes))
        ctrl2 = ControlStore(cfg)
        try:
            tel2 = Telemetry(ctrl2, tool="cli", agent="AutoClaw",
                             agent_kind="autoclaw", task="t-cli")
            tel2.record(rec("search", 900, 4000))
            tel2.record(rec("repo_map", 300, 5000))
        finally:
            ctrl2.conn.close()
        proc = subprocess.run(
            [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg_path),
             "usage"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=180, cwd=str(REPO),
            env={**os.environ, "RAGRAF_MEASURE": "", "RAGRAF_PHASE": "",
                 "RAGRAF_QUERY_ID": ""})
        out = (proc.stdout or "") + (proc.stderr or "")
        check(proc.returncode == 0, "CLI usage выполнен", out[:200])
        check("replacing_output_chars" in out and "replaces_candidates_chars" in out,
              "CLI печатает оба имени", out[-400:])
        check("SUM(result_chars) WHERE replaces=1" in out
              and "SUM(replaces_chars)" in out and "НЕ факт экономии" in out,
              "CLI печатает формулы и «НЕ факт экономии»", out[-400:])
        check("ОЦЕНКА" in out and "строк" in out,
              "CLI помечает строки как ОЦЕНКУ")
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
