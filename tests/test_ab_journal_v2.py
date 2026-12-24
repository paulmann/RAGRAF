"""Проверка журнала A/B v2 (ab-v2-journal-complete).

Карточка: в `usage_call` не было обязательных полей A/B v2 (`query_id`,
`phase`, `accepted`, `hits`, `exit`), non-query CLI (`ensure`, `index`,
`catalog`, `usage`) в журнал не писались вовсе, и отчёт руки B разошёлся с
базой (calls=20 против 12 строк). Проверяется:

  1. догоняющая миграция старой базы: колонки A/B v2 появляются в
     usage_call и usage_session, старая строка цела (NULL — «не записывалось»);
  2. контекст процесса (RAGRAF_PHASE / RAGRAF_QUERY_ID) и поля записи:
     phase, query_id, accepted, hits, exit пишутся и читаются; доля
     заполненных (journal_completeness) считается честно;
  3. measure.record: hits/accepted в строке JSON, phase/query_id из
     окружения при пустом параметре; journal_completeness(rows);
  4. A/B-режим включает замер по умолчанию (<cwd>/.work/measure.jsonl);
  5. CLI end-to-end: `catalog` пишет строку op="catalog" с phase, query_id,
     exit_code, accepted;
  6. ab_audit.py: фикстура из двух рук проходит; приманки (нет phase, нет
     non-query CLI, summary не сходится, строка usage_call без query_id,
     пустая фикстура) валят гейт;
  7. result_hits: список, словарь с известным списком, скаляр/None.

Работа идёт на ВРЕМЕННЫХ базах и файлах: рабочие журналы не изменяются.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime

REPO = pathlib.Path(__file__).resolve().parents[1]
# tools/ добавляется РАНЬШЕ, а src/ вставляется перед ним: иначе
# `import ragraf` находит tools/ragraf.py (скрипт), а не пакет.
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "src"))

from ragraf import measure  # noqa: E402
from ragraf.facade import result_hits  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402
from ragraf.telemetry import CallRecord, Telemetry  # noqa: E402
import ab_audit  # noqa: E402

PASS = 0
FAIL = 0
TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-abjournal-"))
_SAVED_ENV = {k: os.environ.get(k) for k in
              ("RAGRAF_MEASURE", "RAGRAF_PHASE", "RAGRAF_QUERY_ID")}


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def set_env(measure_path=None, phase=None, query=None) -> None:
    for key, value in (("RAGRAF_MEASURE", measure_path),
                       ("RAGRAF_PHASE", phase),
                       ("RAGRAF_QUERY_ID", query)):
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def make_ctrl(db_path: pathlib.Path):
    ctrl = ControlStore.__new__(ControlStore)
    ctrl.cfg = None
    ctrl.conn = sqlite3.connect(str(db_path))
    ctrl.conn.row_factory = sqlite3.Row
    return ctrl


def call_rec(**kw) -> CallRecord:
    base = dict(op="search", rev_id="rev-1", capability="full",
                duration_ms=5.0, found=True, fact_count=2,
                facts_with_span=2, result_chars=120, error=None,
                tool="selftest", arg_hash="", arg_digest="")
    base.update(kw)
    return CallRecord(**base)


print("=" * 78)
print("1. ДОГОНЯЮЩАЯ МИГРАЦИЯ СТАРОЙ БАЗЫ")
print("=" * 78)
OLD_DB = TMP / "old.sqlite"
conn = sqlite3.connect(str(OLD_DB))
conn.executescript("""
CREATE TABLE usage_call (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, ts REAL NOT NULL,
    op TEXT NOT NULL, rev_id TEXT, capability TEXT, duration_ms REAL,
    found INTEGER, fact_count INTEGER, facts_with_span INTEGER,
    result_chars INTEGER, est_tokens INTEGER, replaces INTEGER,
    replaces_chars INTEGER, error TEXT, tool TEXT, agent TEXT, agent_kind TEXT,
    task TEXT, arg_hash TEXT, arg_digest TEXT, token_id TEXT, token_label TEXT,
    stale INTEGER, missed INTEGER, observed_hash TEXT, served_context TEXT);
CREATE TABLE usage_session (
    session_id TEXT PRIMARY KEY, started_at REAL NOT NULL, tool TEXT,
    agent TEXT, agent_kind TEXT, task TEXT, note TEXT,
    token_id TEXT, token_label TEXT);
""")
conn.execute(
    "INSERT INTO usage_call(session_id, ts, op, found, fact_count,"
    " facts_with_span, result_chars, est_tokens, tool, agent)"
    " VALUES('s-old', 1.0, 'search', 1, 1, 1, 50, 12, 'cli', 'Old')")
conn.commit()
conn.close()
set_env()
ctrl_old = make_ctrl(OLD_DB)
tel_old = Telemetry(ctrl_old, tool="selftest", agent="Probe")
cols_call = {r[1] for r in ctrl_old.conn.execute("PRAGMA table_info(usage_call)")}
cols_sess = {r[1] for r in ctrl_old.conn.execute("PRAGMA table_info(usage_session)")}
for col in ("phase", "query_id", "accepted", "hits", "exit"):
    check(col in cols_call, f"usage_call: колонка {col} добавлена")
for col in ("phase", "query_id"):
    check(col in cols_sess, f"usage_session: колонка {col} добавлена")
old_row = ctrl_old.conn.execute(
    "SELECT phase, query_id, accepted, hits, exit FROM usage_call"
    " WHERE session_id = 's-old'").fetchone()
check(old_row is not None, "старая строка usage_call цела после миграции")
check(all(old_row[c] is None for c in ("phase", "query_id", "accepted",
                                       "hits", "exit")),
      "у старой строки поля A/B v2 — NULL («не записывалось»)", str(dict(old_row)))
old_summary = tel_old.summary()
check(old_summary["calls_total"] == 1, "старая строка учтена в сводке")
check(old_summary["journal_completeness"] == 0.0,
      "journal_completeness старой выборки = 0.0",
      str(old_summary["journal_completeness"]))
# Новый CallRecord на мигрированной базе пишется целиком.
tel_old.record(call_rec(op="symbol", phase="", query_id="", accepted=1,
                        hits=4, exit_code=0))
new_row = ctrl_old.conn.execute(
    "SELECT accepted, hits, exit FROM usage_call WHERE op = 'symbol'").fetchone()
check((new_row["accepted"], new_row["hits"], new_row["exit"]) == (1, 4, 0),
      "новый CallRecord пишется в мигрированную базу",
      str(dict(new_row)))
ctrl_old.conn.close()

print()
print("=" * 78)
print("2. КОНТЕКСТ ОКРУЖЕНИЯ, ПОЛЯ ЗАПИСИ, ДОЛЯ ЗАПОЛНЕННЫХ")
print("=" * 78)
DB2 = TMP / "full.sqlite"
set_env(phase="B", query="q01")
ctrl2 = make_ctrl(DB2)
tel2 = Telemetry(ctrl2, tool="selftest", agent="Probe")
check(tel2.phase == "B", "phase взят из RAGRAF_PHASE", repr(tel2.phase))
check(tel2.query_id == "q01", "query_id взят из RAGRAF_QUERY_ID",
      repr(tel2.query_id))
sess_row = ctrl2.conn.execute(
    "SELECT phase, query_id FROM usage_session WHERE session_id = ?",
    (tel2.session_id,)).fetchone()
check((sess_row["phase"], sess_row["query_id"]) == ("B", "q01"),
      "usage_session несёт phase и query_id", str(dict(sess_row)))
tel2.record(call_rec(op="search", phase="", query_id="", accepted=1,
                     hits=3, exit_code=0))
row2 = ctrl2.conn.execute(
    "SELECT phase, query_id, accepted, hits, exit FROM usage_call"
    " WHERE op = 'search'").fetchone()
check((row2["phase"], row2["query_id"], row2["accepted"], row2["hits"],
       row2["exit"]) == ("B", "q01", 1, 3, 0),
      "вызов записан с phase, query_id, accepted, hits, exit",
      str(dict(row2)))
s2 = tel2.summary()
check(s2["journal_completeness"] == 1.0, "полнота полной выборки = 1.0",
      str(s2["journal_completeness"]))
check(s2["calls_with_ab_fields"] == 1, "calls_with_ab_fields = 1")
# Явные поля записи сильнее контекста процесса.
tel2.record(call_rec(op="code", phase="A", query_id="q02", accepted=0,
                     hits=None, exit_code=1, error="demo",
                     found=False))
row3 = ctrl2.conn.execute(
    "SELECT phase, query_id, accepted, hits, exit FROM usage_call"
    " WHERE op = 'code'").fetchone()
check((row3["phase"], row3["query_id"], row3["accepted"], row3["hits"],
       row3["exit"]) == ("A", "q02", 0, None, 1),
      "поля записи сильнее окружения; hits None — «не применимо»",
      str(dict(row3)))
# Выборка из полной и старой строки: полнота честная дробь.
DB3 = TMP / "mixed.sqlite"
shutil.copyfile(OLD_DB, DB3)
ctrl3 = make_ctrl(DB3)
set_env(phase="B", query="q01")
tel3 = Telemetry(ctrl3, tool="selftest", agent="Probe")
tel3.record(call_rec(op="search", exit_code=0, accepted=1, hits=2))
s3 = tel3.summary()
# В копии OLD_DB три строки: старая (NULL), записанная без контекста
# (тоже NULL — окружение было пусто) и одна полная → 1 из 3.
check(s3["calls_total"] == 3 and s3["journal_completeness"] == 0.3333,
      "полнота смешанной выборки = 1/3 (неполные строки не считаются)",
      f"{s3['calls_total']} / {s3['journal_completeness']}")
# Согласованный снимок по границе ts: окно until_ts/since_ts отсекает
# строки по времени записи.
ctrl2.conn.close()
ctrl3.conn.close()
DB4 = TMP / "window.sqlite"
ctrl4 = make_ctrl(DB4)
set_env(phase="B", query="q01")
tel4 = Telemetry(ctrl4, tool="selftest", agent="Probe")
tel4.record(call_rec(op="search", exit_code=0, accepted=1, hits=2))
boundary = time.time() + 0.05
time.sleep(0.1)
tel4.record(call_rec(op="late", phase="A", query_id="q02", exit_code=0,
                     accepted=1, hits=1))
s_all = tel4.summary()
s_cut = tel4.summary(until_ts=boundary)
check(s_all["calls_total"] == 2, "без границы выборка видит 2 вызова")
check(s_cut["calls_total"] == 1 and s_cut["filter"]["until_ts"] == boundary,
      "until_ts отсекает позднюю запись (1 из 2)",
      f"{s_cut['calls_total']} / {s_cut['filter'].get('until_ts')}")
s_since = tel4.summary(since_ts=boundary)
check(s_since["calls_total"] == 1, "since_ts оставляет только позднюю запись",
      str(s_since["calls_total"]))
ctrl4.conn.close()
set_env()

print()
print("=" * 78)
print("3. measure.record: HITS/ACCEPTED, ОКРУЖЕНИЕ, JOURNAL_COMPLETENESS")
print("=" * 78)
MJ = TMP / "m1.jsonl"
set_env(measure_path=str(MJ), phase="A", query="q7")
entry = measure.record(op="search", payload="x" * 40, ms=1.5, found=True,
                       stale=False, rev="r1", exit_code=0, hits=3,
                       accepted=1)
check(entry.get("phase") == "A" and entry.get("query_id") == "q7",
      "пустые phase/query_id взяты из окружения",
      f"{entry.get('phase')!r}/{entry.get('query_id')!r}")
check(entry.get("hits") == 3 and entry.get("accepted") == 1,
      "hits и accepted в строке замера",
      f"{entry.get('hits')}/{entry.get('accepted')}")
rows = measure.read(MJ)
check(len(rows) == 1 and rows[0].get("hits") == 3,
      "строка читается из JSONL с полями A/B v2")
entry2 = measure.record(op="ensure", payload="", ms=200.0, found=True,
                        stale=False, rev="r1", exit_code=0, phase="C",
                        query_id="q8", accepted=1)
check(entry2.get("phase") == "C" and entry2.get("query_id") == "q8",
      "явная фаза сильнее окружения")
check(entry2.get("hits") is None, "hits None — «не применимо» (ensure)")
rows = measure.read(MJ)
check(measure.journal_completeness(rows) == 1.0,
      "journal_completeness полного журнала = 1.0")
rows.append({"phase": "C", "query_id": "", "exit_code": 0})
check(measure.journal_completeness(rows) == 0.6667,
      "journal_completeness 2 из 3 = 0.6667",
      str(measure.journal_completeness(rows)))
check(measure.journal_completeness([]) is None,
      "пустой журнал — None, а не 1.0")
set_env()

print()
print("=" * 78)
print("4. A/B-РЕЖИМ ВКЛЮЧАЕТ ЗАМЕР ПО УМОЛЧАНИЮ")
print("=" * 78)
set_env()
check(measure.enabled() is False and measure.target() is None,
      "вне замера (ни переменных, ни контекста) — выключен")
set_env(phase="B")
check(measure.enabled() is True, "RAGRAF_PHASE задан → замер включён")
check(measure.target() == pathlib.Path.cwd() / ".work" / "measure.jsonl",
      "цель по умолчанию — <cwd>/.work/measure.jsonl",
      str(measure.target()))
set_env(query="q01")
check(measure.enabled() is True, "один RAGRAF_QUERY_ID тоже включает замер")
set_env(measure_path=str(MJ))
check(measure.target() == MJ, "явный RAGRAF_MEASURE сильнее умолчания")
set_env()

print()
print("=" * 78)
print("5. CLI END-TO-END: CATALOG ПИШЕТ СТРОКУ ЗАМЕРА")
print("=" * 78)
MC = TMP / "cli-measure.jsonl"
env = dict(os.environ)
env.update({"RAGRAF_MEASURE": str(MC), "RAGRAF_PHASE": "B",
            "RAGRAF_QUERY_ID": "q-cli-1"})
env.pop("RAGRAF_DEBUG", None)
proc = subprocess.run(
    [sys.executable, str(REPO / "tools" / "ragraf.py"), "catalog"],
    cwd=str(REPO), env=env, capture_output=True, text=True, timeout=120,
    encoding="utf-8", errors="replace")
check(proc.returncode == 0, "`catalog` выполнился с кодом 0",
      f"код {proc.returncode}: {proc.stderr[-300:]}")
cli_rows = measure.read(MC)
cat_rows = [r for r in cli_rows if r.get("op") == "catalog"]
check(len(cat_rows) == 1, "в журнале одна строка op='catalog'",
      f"ops: {[r.get('op') for r in cli_rows]}")
if cat_rows:
    r = cat_rows[0]
    check(r.get("phase") == "B" and r.get("query_id") == "q-cli-1",
          "строка CLI несёт phase и query_id",
          f"{r.get('phase')!r}/{r.get('query_id')!r}")
    check(r.get("exit_code") == 0 and r.get("accepted") == 1,
          "exit_code 0 и accepted 1 у успешной команды",
          f"{r.get('exit_code')}/{r.get('accepted')}")
    check(r.get("hits") is None, "hits None у non-query CLI")

print()
print("=" * 78)
print("6. ab_audit.py: ФИКСТУРА ИЗ ДВУХ РУК И ПРИМАНКИ")
print("=" * 78)


def arm_rows(arm: str) -> list[dict]:
    base = {"phase": arm, "exit_code": 0, "found": True, "stale": False,
            "rev": "rev-1", "args_digest": "0000000000000000", "ms": 1.0,
            "hits": 2, "accepted": 1, "tokens_method": "approx:chars/4"}
    return [
        dict(base, ts="2026-12-23T12:00:00+0300", op="search",
             query_id="q01", chars=100, tokens=25),
        dict(base, ts="2026-12-23T12:00:01+0300", op="symbol",
             query_id="q02", chars=120, tokens=30),
        dict(base, ts="2026-12-23T12:00:02+0300", op="catalog",
             query_id="q02", chars=80, tokens=20, hits=None),
    ]


def make_sqlite(path: pathlib.Path, rows: list[tuple]) -> None:
    conn = sqlite3.connect(str(path))
    conn.executescript("""
    CREATE TABLE usage_call (id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT, ts REAL, op TEXT, phase TEXT, query_id TEXT,
        accepted INTEGER, hits INTEGER, exit INTEGER);
    CREATE TABLE usage_session (session_id TEXT PRIMARY KEY, started_at REAL,
        phase TEXT, query_id TEXT);
    """)
    for idx, (phase, query_id) in enumerate(rows):
        conn.execute(
            "INSERT INTO usage_call(session_id, ts, op, phase, query_id,"
            " accepted, hits, exit) VALUES('s1', ?, 'search', ?, ?, 1, 2, 0)",
            (float(idx), phase, query_id))
    conn.execute(
        "INSERT INTO usage_session(session_id, started_at, phase, query_id)"
        " VALUES('s1', 1.0, ?, ?)", (rows[0][0], rows[0][1]) if rows
        else (None, None))
    conn.commit()
    conn.close()


def make_arm(parent: pathlib.Path, arm: str, rows=None,
             summary: dict | None = None, sqlite_rows=None) -> pathlib.Path:
    d = parent / arm
    d.mkdir(parents=True, exist_ok=True)
    rows = arm_rows(arm) if rows is None else rows
    (d / "measure.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8", newline="\n")
    if summary is None:
        summary = {"calls_total": len(rows),
                   "chars_total": sum(r.get("chars", 0) for r in rows),
                   "tokens_total": sum(r.get("tokens", 0) for r in rows)}
    (d / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False), encoding="utf-8")
    make_sqlite(d / "control.sqlite",
                sqlite_rows if sqlite_rows is not None
                else [(arm, "q01"), (arm, "q02")])
    return d


FIX = TMP / "fixture-ok"
make_arm(FIX, "A")
make_arm(FIX, "B")
res = ab_audit.audit_fixture(FIX)
check(res["ok"] is True, "фикстура из двух рук проходит",
      json.dumps(res, ensure_ascii=False)[:400])
proc = subprocess.run(
    [sys.executable, str(REPO / "tools" / "ab_audit.py"), str(FIX), "--json"],
    capture_output=True, text=True, timeout=60, encoding="utf-8",
    errors="replace")
check(proc.returncode == 0, "CLI ab_audit.py: код 0 на чистой фикстуре",
      f"код {proc.returncode}: {proc.stdout[-300:]} {proc.stderr[-300:]}")
try:
    parsed = json.loads(proc.stdout)
    check(parsed.get("ok") is True, "CLI ab_audit.py --json: ok=true")
except Exception as exc:  # noqa: BLE001
    check(False, "CLI ab_audit.py --json разобран", f"{type(exc).__name__}: {exc}")

# Приманка 1: одна строка без phase.
rows_bad = arm_rows("A")
rows_bad[1]["phase"] = ""
FIX1 = TMP / "fixture-no-phase"
make_arm(FIX1, "A", rows=rows_bad)
make_arm(FIX1, "B")
res1 = ab_audit.audit_fixture(FIX1)
check(res1["ok"] is False, "приманка: строка без phase валит гейт")
check(any("без phase" in f for a in res1["arms"] for f in a["findings"]),
      "находка называет «без phase»")

# Приманка 2: нет non-query CLI (только query-строки).
rows_no_nq = [r for r in arm_rows("A") if r["op"] != "catalog"]
rows_no_nq[0]["chars"] = 180
rows_no_nq[1]["chars"] = 120
FIX2 = TMP / "fixture-no-nonquery"
make_arm(FIX2, "A", rows=rows_no_nq)
make_arm(FIX2, "B")
res2 = ab_audit.audit_fixture(FIX2)
check(res2["ok"] is False, "приманка: нет non-query CLI валит гейт")
check(any("non-query" in f for a in res2["arms"] for f in a["findings"]),
      "находка называет non-query CLI")

# Приманка 3: summary.calls_total не сходится с JSONL.
FIX3 = TMP / "fixture-summary"
make_arm(FIX3, "A", summary={"calls_total": 20, "chars_total": 300})
make_arm(FIX3, "B")
res3 = ab_audit.audit_fixture(FIX3)
check(res3["ok"] is False, "приманка: summary.calls_total=20 валит гейт")
check(any("summary.calls_total=20" in f
          for a in res3["arms"] for f in a["findings"]),
      "находка называет расхождение summary.calls_total")

# Приманка 4: в usage_call строка без query_id.
FIX4 = TMP / "fixture-sqlite"
make_arm(FIX4, "A", sqlite_rows=[("A", "q01"), ("A", "")])
make_arm(FIX4, "B")
res4 = ab_audit.audit_fixture(FIX4)
check(res4["ok"] is False, "приманка: usage_call без query_id валит гейт")
check(any("usage_call" in f and "query_id" in f
          for a in res4["arms"] for f in a["findings"]),
      "находка называет строку usage_call без query_id")

# Приманка 5: пустая фикстура.
EMPTY = TMP / "fixture-empty"
EMPTY.mkdir()
res5 = ab_audit.audit_fixture(EMPTY)
check(res5["ok"] is False, "приманка: пустая фикстура валит гейт")
proc = subprocess.run(
    [sys.executable, str(REPO / "tools" / "ab_audit.py"), str(EMPTY)],
    capture_output=True, text=True, timeout=60, encoding="utf-8",
    errors="replace")
check(proc.returncode == 1, "CLI ab_audit.py: код 1 на пустой фикстуре",
      f"код {proc.returncode}")

# Приманка 6: нет колонок A/B v2 в control.sqlite.
FIX6 = TMP / "fixture-oldcols"
d6 = make_arm(FIX6, "A")
(FIX6 / "B").mkdir()
make_arm(FIX6, "B")
conn = sqlite3.connect(str(d6 / "control.sqlite"))
conn.executescript("DELETE FROM usage_call;"
                   "ALTER TABLE usage_call DROP COLUMN phase;")
conn.commit()
conn.close()
res6 = ab_audit.audit_fixture(FIX6)
check(res6["ok"] is False, "приманка: старая схема control.sqlite валит гейт")

# Приманка 7 / согласованный снимок: поздняя строка без phase и query_id.
# Без границы гейт валит; с --until-ts раньше неё снимок чист (та же граница
# отсекает строку и в JSONL, и в control.sqlite).
BOUND = datetime.fromisoformat("2026-12-23T12:30:00+03:00").timestamp()
FIX7 = TMP / "fixture-boundary"
make_arm(FIX7, "A")
make_arm(FIX7, "B")
late = dict(arm_rows("A")[0], ts="2026-12-23T13:00:00+0300",
            phase="", query_id="", op="search", chars=40, tokens=10)
with (FIX7 / "A" / "measure.jsonl").open("a", encoding="utf-8",
                                         newline="\n") as fh:
    fh.write(json.dumps(late, ensure_ascii=False) + "\n")
res7_plain = ab_audit.audit_fixture(FIX7)
check(res7_plain["ok"] is False,
      "без границы поздняя строка без phase валит гейт")
res7_cut = ab_audit.audit_fixture(FIX7, until_ts=BOUND)
check(res7_cut["ok"] is True,
      "с --until-ts поздняя строка вне снимка — гейт проходит",
      json.dumps(res7_cut, ensure_ascii=False)[:300])
stats_a = res7_cut["stats"].get("A", {})
check(stats_a.get("rows") == 3 and stats_a.get("rows_all") == 4,
      "снимок по границе: 3 строки из 4",
      f"{stats_a.get('rows')}/{stats_a.get('rows_all')}")
proc = subprocess.run(
    [sys.executable, str(REPO / "tools" / "ab_audit.py"), str(FIX7),
     "--until-ts", "2026-12-23T12:30:00+03:00"],
    capture_output=True, text=True, timeout=60, encoding="utf-8",
    errors="replace")
check(proc.returncode == 0, "CLI ab_audit.py --until-ts ISO: код 0",
      f"код {proc.returncode}: {proc.stdout[-200:]} {proc.stderr[-200:]}")
proc = subprocess.run(
    [sys.executable, str(REPO / "tools" / "ab_audit.py"), str(FIX7),
     "--until-ts", "не-дата"],
    capture_output=True, text=True, timeout=60, encoding="utf-8",
    errors="replace")
check(proc.returncode == 2, "CLI ab_audit.py: кривая --until-ts → код 2",
      f"код {proc.returncode}")

print()
print("=" * 78)
print("7. result_hits: ДЛИНА ВЫДАЧИ")
print("=" * 78)
check(result_hits({"result": [1, 2, 3]}) == 3, "список → длина")
check(result_hits({"result": {"hits": [{"p": 1}, {"p": 2}]}}) == 2,
      "словарь с hits → длина hits")
check(result_hits({"result": {"families": [{"a": 1}]}}) == 1,
      "словарь с families → длина families")
check(result_hits({"result": {"n": 5}}) is None,
      "словарь без известного списка → None")
check(result_hits({"result": "text"}) is None, "скаляр → None")
check(result_hits({}) is None and result_hits(None) is None,
      "пусто/None → None")

# Уборка.
for key, value in _SAVED_ENV.items():
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value
shutil.rmtree(TMP, ignore_errors=True)

print()
print("=" * 78)
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
