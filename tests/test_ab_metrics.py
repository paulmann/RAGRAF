"""Метрики A/B из журнала (ab-metrics-from-journal) и сверка фаз.

Карточки круга 2:
  * ab-metrics-from-journal: ручной make-metrics.ps1 руки B записал
    facts_with_file_line=0 при SUM(facts_with_span)=813, builds 0/0 при 16
    сборках, files.created=0 при 27 добавленных файлах, phases.report=502
    вместо 20,8 с. tools/ab_metrics.py считает метрики из measure.jsonl +
    control.sqlite + phases.jsonl + логов + git; ab_audit ловит подмену.
  * phase-journal-cross-check: только парные start/end одной фазы; «end без
    start» отдельно; фазы с 0 вызовов/0 с при непустой работе — warn;
    покрытие wall-clock; A `start P1 → end P2` даёт P1 975,5 с.

Проверяется:
  1. на фикстуре круга 2 (B): calls=50, chars_total=350 860, tokens=113 037,
     facts_with_file_line=813, 48 usage_call; replaces 29/26 и 73 959/73 953;
  2. ab_audit ловит metrics.json с facts_with_file_line=0 (и пропускает верный);
  3. синтетическая рука: measure + control.sqlite + логи + git;
  4. фазы B-образные: REPORT 20,802 с (не 502), P2/P3 — 0 вызовов/0,001 с warn;
  5. фазы A (фикстура): P1 975,5 с и end_without_start P2;
  6. покрытие wall-clock и «без вызовов дольше порога» — предупреждения.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO / "tools"), str(REPO / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import ab_audit  # noqa: E402
import ab_metrics  # noqa: E402

ROUND2 = REPO / ".work" / "ab-mdviewer-compare" / "round2" / "data"
FIXTURE = ROUND2 / "ab_audit_fixture"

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


def make_usage_db(path: Path) -> None:
    conn = sqlite3.connect(str(path))
    conn.executescript("""
    CREATE TABLE usage_call (
        id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, ts REAL,
        op TEXT, found INTEGER, fact_count INTEGER, facts_with_span INTEGER,
        result_chars INTEGER, replaces INTEGER, replaces_claimed INTEGER,
        phase TEXT, query_id TEXT, error TEXT);
    CREATE TABLE usage_session (session_id TEXT PRIMARY KEY, started_at REAL,
        phase TEXT, query_id TEXT);
    """)
    rows = [
        ("symbol", 1, 2, 2, 800, 1, 25.0, "P1", "Q01"),
        ("search", 1, 1, 1, 500, 1, 26.0, "P1", "Q01"),
        ("references", 0, 0, 0, 2, 1, 27.0, "P1", "-"),   # пустой ответ
        ("dead_code", 1, 5, 5, 4000, 0, 28.0, "RECON", "Q02"),
    ]
    for op, found, facts, span, chars, replaces, ts, phase, qid in rows:
        conn.execute(
            "INSERT INTO usage_call(op, found, fact_count, facts_with_span,"
            " result_chars, replaces, replaces_claimed, phase, query_id, ts)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (op, found, facts, span, chars, replaces, replaces, phase, qid, ts))
    conn.commit()
    conn.close()


print("=" * 78)
print("1. ФИКСТУРА КРУГА 2: МЕТРИКИ ИЗ ЖУРНАЛА B")
print("=" * 78)
if (FIXTURE / "B" / "measure.jsonl").exists():
    data = ab_metrics.compute_arm(FIXTURE / "B")
    check(data["calls"] == 50, "calls=50", str(data["calls"]))
    check(data["chars_total"] == 350860, "chars_total=350 860", str(data["chars_total"]))
    check(data["tokens_total"] == 113037, "tokens=113 037", str(data["tokens_total"]))
    check(data["facts_with_file_line"] == 813, "facts_with_file_line=813",
          str(data["facts_with_file_line"]))
    check(data["usage_call"] == 48, "usage_call=48", str(data["usage_call"]))
    check(data["distinct_ops"] == 16, "distinct_ops=16", str(data["distinct_ops"]))
    rep = data["replaces"]
    check((rep["claimed"], rep["verified"]) == (29, 26)
          and (rep["claimed_chars"], rep["verified_chars"]) == (73959, 73953),
          "замены: 29/26 и 73 959/73 953", str(rep))
    check(data["query_id_conformance"] == 0.66 and data["query_id_missing"] == 16
          and data["query_id_labels"] == {"Mermaid known gaps": 1},
          "query_id: conformance 0.66, 16 «-», 1 свободная метка",
          str((data["query_id_conformance"], data["query_id_missing"],
               data["query_id_labels"])))
    proc = subprocess.run(
        [sys.executable, str(REPO / "tools" / "ab_metrics.py"),
         str(FIXTURE / "B"), "--json"],
        capture_output=True, text=True, timeout=60, encoding="utf-8",
        errors="replace")
    check(proc.returncode == 0 and json.loads(proc.stdout)["calls"] == 50,
          "CLI ab_metrics.py --json: код 0 и calls=50", proc.stderr[-200:])
else:
    check(False, "фикстура круга 2 существует", str(FIXTURE))

print()
print("=" * 78)
print("2. AB_AUDIT ЛОВИТ ПОДМЕНУ facts_with_file_line=0")
print("=" * 78)
tmp = Path(tempfile.mkdtemp(prefix="ragraf-abm-"))
try:
    arm = tmp / "B"
    shutil.copytree(FIXTURE / "B", arm)
    good = {
        "ragraf": {"enabled": True, "calls": 50, "distinct_ops": 16,
                   "facts_with_file_line": 813},
        "tool_calls": {"ragraf": 50},
    }
    (arm / "metrics.json").write_text(json.dumps(good), encoding="utf-8")
    res_ok = ab_audit.audit_arm(arm)
    check(res_ok["ok"] is True,
          "верный metrics.json проходит", str(res_ok["findings"]))
    bad = json.loads(json.dumps(good))
    bad["ragraf"]["facts_with_file_line"] = 0
    (arm / "metrics.json").write_text(json.dumps(bad), encoding="utf-8")
    res_bad = ab_audit.audit_arm(arm)
    check(res_bad["ok"] is False, "подмена facts_with_file_line=0 валит гейт")
    check(any("facts_with_file_line=0" in f and "813" in f
              for f in res_bad["findings"]),
          "находка называет 0 и пересчёт 813", str(res_bad["findings"]))

    print()
    print("=" * 78)
    print("3. СИНТЕТИЧЕСКАЯ РУКА: MEASURE + CONTROL + ЛОГИ + GIT")
    print("=" * 78)
    synth = tmp / "synth"
    synth.mkdir()
    rows = [
        {"ts": "2026-12-24T10:05:00+0300", "op": "symbol", "args_digest": "aaaa",
         "chars": 120, "tokens": 30, "tokens_method": "tiktoken:o200k_base",
         "phase": "P1", "query_id": "Q01", "exit_code": 0, "hits": 1,
         "accepted": 1, "phase_source": "cli"},
        {"ts": "2026-12-24T10:00:05+0300", "op": "ensure", "args_digest": "bbbb",
         "chars": 80, "tokens": 20, "tokens_method": "tiktoken:o200k_base",
         "phase": "SETUP", "query_id": "-", "exit_code": 0, "hits": None,
         "accepted": 1, "phase_source": "env"},
    ]
    (synth / "measure.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    make_usage_db(synth / "control.sqlite")
    logs = synth / "logs"
    logs.mkdir()
    (logs / "build-1.log").write_text("» build\n» build\n", encoding="utf-8")
    (logs / "test-1.log").write_text("» test\nFAILED — 1\n", encoding="utf-8")
    events = [
        {"event": "start", "phase": "SETUP", "ts": "2026-12-24T10:00:00+03:00"},
        {"event": "end", "phase": "SETUP", "ts": "2026-12-24T10:00:30+03:00"},
        {"event": "start", "phase": "P1", "ts": "2026-12-24T10:00:30+03:00"},
        {"event": "end", "phase": "P1", "ts": "2026-12-24T10:20:00+03:00"},
    ]
    (synth / "phases.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")
    s = ab_metrics.compute_arm(synth, logs_dir=logs)
    check(s["calls"] == 2 and s["chars_total"] == 200 and s["tokens_total"] == 50,
          "measure: calls 2, chars 200, tokens 50",
          str((s["calls"], s["chars_total"], s["tokens_total"])))
    check(s["ops_used"] == {"ensure": 1, "symbol": 1} and s["distinct_ops"] == 2,
          "ops_used и distinct_ops", str(s["ops_used"]))
    check(s["facts_with_file_line"] == 8, "facts_with_file_line = SUM(facts_with_span) = 8",
          str(s["facts_with_file_line"]))
    check(s["replaces"] == {"claimed": 3, "verified": 2, "claimed_chars": 1302,
                            "verified_chars": 1300},
          "пустой references не в проверенном счётчике (2 из 3; 1300)",
          str(s["replaces"]))
    check(s["builds"]["attempts"] == 2 and s["builds"]["failures"] == 1,
          "сборки по логам: 2 попытки, 1 провал", str(s["builds"]))
    ph = s["phases"]
    check(ph["paired_seconds"].get("P1") == 1170.0 and
          ph["paired_seconds"].get("SETUP") == 30.0,
          "парные интервалы фаз посчитаны", str(ph["paired_seconds"]))
    check(ph["wall_seconds"] == 1200.0 and ph["uncovered_seconds"] == 0.0,
          "покрытие wall-clock", f"{ph['wall_seconds']} / {ph['uncovered_seconds']}")
    check(any("P1" in w and "без вызовов" in w for w in ph["warnings"]),
          "предупреждение: после вызова до конца фазы > порога без вызовов",
          str(ph["warnings"]))

    print()
    print("=" * 78)
    print("4. ФАЗЫ B-ОБРАЗНЫЕ: REPORT 20,802 (НЕ 502), P2/P3 — WARN")
    print("=" * 78)
    b_events = [
        ("start", "P1", "2026-12-24T12:04:28.765+03:00"),
        ("end", "P1", "2026-12-24T12:24:23.183+03:00"),
        ("start", "P2", "2026-12-24T12:24:23.193+03:00"),
        ("end", "P2", "2026-12-24T12:24:23.194+03:00"),
        ("start", "P3", "2026-12-24T12:24:23.194+03:00"),
        ("end", "P3", "2026-12-24T12:24:23.195+03:00"),
        ("start", "VERIFY", "2026-12-24T12:24:23.195+03:00"),
        ("end", "VERIFY", "2026-12-24T12:24:40.937+03:00"),
        ("start", "REPORT", "2026-12-24T12:24:40.937+03:00"),
        ("end", "REPORT", "2026-12-24T12:25:01.465+03:00"),
        ("end", "REPORT", "2026-12-24T12:32:41.706+03:00"),
        ("start", "VERIFY", "2026-12-24T12:33:48.371+03:00"),
        ("end", "VERIFY", "2026-12-24T12:34:00.162+03:00"),
        ("start", "REPORT", "2026-12-24T12:34:00.687+03:00"),
        ("end", "REPORT", "2026-12-24T12:34:00.961+03:00"),
    ]
    evs = [{"event": k, "phase": p, "ts": t} for k, p, t in b_events]
    mrows = [{"ts": "2026-12-24T12:10:00+03:00", "phase": "P1"},
             {"ts": "2026-12-24T12:20:00+03:00", "phase": "P1"}]
    bp = ab_metrics.parse_phases(evs, mrows)
    check(abs(bp["paired_seconds"]["REPORT"] - 20.802) < 0.01,
          "REPORT — парный интервал 20,802 с, а не 502",
          str(bp["paired_seconds"].get("REPORT")))
    check(len(bp["end_without_start"]) == 1
          and bp["end_without_start"][0]["phase"] == "REPORT",
          "end без start перечислен отдельно", str(bp["end_without_start"]))
    check(bp["calls_by_phase"].get("P2") == 0 and bp["calls_by_phase"].get("P3") == 0
          and any("P2" in w and "0 вызовов" in w for w in bp["warnings"])
          and any("P3" in w and "0 вызовов" in w for w in bp["warnings"]),
          "P2/P3: 0 вызовов, 0 с при непустой работе — warn",
          str(bp["warnings"]))
    check(bp["uncovered_seconds"] > 0,
          "покрытие wall-clock названо (непокрытое время есть)",
          str(bp["uncovered_seconds"]))

    print()
    print("=" * 78)
    print("5. ФАЗЫ A (ФИКСТУРА): P1 975,5 С И END-БЕЗ-START")
    print("=" * 78)
    a_events = ab_metrics.read_rows(FIXTURE / "A" / "phases.jsonl")
    ap = ab_metrics.parse_phases(a_events, [])
    check(abs(ap["sequential_seconds"]["P1"] - 975.5) < 0.1,
          "P1 = 975,5 с (start P1 закрыт end P2)",
          str(ap["sequential_seconds"].get("P1")))
    check([x["phase"] for x in ap["end_without_start"]] == ["P2"],
          "end без start: P2", str(ap["end_without_start"]))
    check([x["phase"] for x in ap["start_without_end"]] == ["P1"],
          "start без end: P1", str(ap["start_without_end"]))
    # ab_audit для руки без measure: not_applicable и фазы в stats/warnings.
    res_a = ab_audit.audit_arm(FIXTURE / "A")
    check(res_a["ok"] is True and res_a.get("not_applicable") is True,
          "рука A без measure — not_applicable, не провал", str(res_a.get("reason")))
    check(abs(res_a["stats"]["phases"]["sequential_seconds"]["P1"] - 975.5) < 0.1,
          "ab_audit называет P1 975,5 с у A",
          str(res_a["stats"].get("phases", {}).get("sequential_seconds")))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print()
print("=" * 78)
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
