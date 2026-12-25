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

print()
print("=" * 78)
print("8. measure-args-digest-kwargs: KWARGS В ARGS_DIGEST")
print("=" * 78)
from types import SimpleNamespace  # noqa: E402

from ragraf.facade import Facade  # noqa: E402

MKW = TMP / "kwargs.jsonl"


def via_facade(op_name: str, args: tuple = (), kwargs: dict | None = None,
               phase: str = "", query: str = "") -> dict:
    """Вызвать фасадный `_measure` с kwargs — как это делает CLI."""
    set_env(measure_path=str(MKW), phase=phase or None, query=query or None)
    stub = SimpleNamespace(measure_phase="", measure_query="")
    Facade._measure(stub, op_name,
                    {"found": True, "index_rev": "rev-1", "result": []},
                    1.0, None, args, kwargs or {})
    return measure.read(MKW)[-1]


row_a = via_facade("op_repo_map", kwargs={"scope": "src", "budget_tokens": 500,
                                          "detail": "compact"})
row_b = via_facade("op_repo_map", kwargs={"scope": "src", "budget_tokens": 2000,
                                          "detail": "normal"})
empty_digest = measure.args_digest("")
check(row_a["args_digest"] != row_b["args_digest"],
      "repo_map с разными detail/budget даёт разные args_digest",
      f"{row_a['args_digest']} / {row_b['args_digest']}")
check(row_a["args_digest"] != empty_digest
      and row_b["args_digest"] != empty_digest,
      "digest kwargs-вызова не пустой (не sha256 пустой строки)")
check("detail=compact" in row_a["args_label"]
      and "budget_tokens=500" in row_a["args_label"],
      "args_label называет значимые опции", row_a.get("args_label"))
row_c = via_facade("op_dead_code", kwargs={"scope": "src", "limit": 5})
check(row_c["args_digest"] != empty_digest and "limit=5" in row_c["args_label"],
      "dead_code(scope, limit) — digest и метка с опциями",
      f"{row_c['args_digest']} {row_c['args_label']}")
row_none = via_facade("op_index_status")
check(row_none["args_digest"] == "no_args"
      and row_none["args_label"] == "no_args",
      "вызов без аргументов — явный признак no_args, а не пустая строка",
      f"{row_none['args_digest']!r} / {row_none['args_label']!r}")
row_pos = via_facade("op_symbol", args=("Cli",))
check(row_pos["args_digest"] != empty_digest
      and "arg0=Cli" in row_pos["args_label"],
      "позиционный аргумент отражён в метке", str(row_pos["args_label"]))
rows_m = measure.read(MKW)
check(all(r.get("args_digest") and r.get("args_label") for r in rows_m),
      "у каждой строки есть digest и читаемая метка запроса",
      str([(r.get("op"), r.get("args_digest"), r.get("args_label")) for r in rows_m]))
check(row_a.get("phase_source") == "none"
      and via_facade("op_index_status", phase="P9").get("phase_source") == "env",
      "источник phase: env при переменной, none без неё",
      f"{row_a.get('phase_source')} / {via_facade('op_index_status', phase='P9').get('phase_source')}")
set_env(measure_path=str(MKW))
stub_cli = SimpleNamespace(measure_phase="P1", measure_query="Q01")
Facade._measure(stub_cli, "op_symbol", {"found": True, "index_rev": "r", "result": []},
                1.0, None, (), {"name": "X"})
row_cli = measure.read(MKW)[-1]
check(row_cli.get("phase_source") == "cli"
      and row_cli.get("query_id_source") == "cli"
      and row_cli.get("phase") == "P1" and row_cli.get("query_id") == "Q01",
      "явная метка CLI сильнее окружения, источник cli",
      str({k: row_cli.get(k) for k in ("phase", "query_id", "phase_source",
                                        "query_id_source")}))
set_env()

print()
print("=" * 78)
print("9. query-id-conformance-gate: QNN ОТДЕЛЬНО ОТ ПОЛНОТЫ")
print("=" * 78)
qrows = ([{"query_id": "Q%02d" % (i % 10 + 1), "phase": "B", "exit_code": 0} for i in range(33)]
         + [{"query_id": "-", "phase": "B", "exit_code": 0} for _ in range(16)]
         + [{"query_id": "Mermaid known gaps", "phase": "B", "exit_code": 0}])
qs = measure.query_id_stats(qrows)
check(qs["conformance"] == 0.66 and qs["conforming"] == 33,
      "соответствие Qnn = 33/50 = 0.66", str(qs))
check(qs["missing"] == 16 and qs["labels"] == {"Mermaid known gaps": 1},
      "16 «-» и 1 свободная метка в счётчиках", str(qs))
check(measure.journal_completeness(qrows) == 1.0,
      "полнота остаётся 1.0 (любой непустой query_id)", str(measure.journal_completeness(qrows)))
qs_label = measure.query_id_stats(qrows, allow_label=True)
check(qs_label["conformance"] == 0.68 and qs_label["labels"] == {},
      "--allow-label считает свободную метку named", str(qs_label))
check(measure.classify_query_id("named: custom") == "named"
      and measure.classify_query_id("-") == "missing"
      and measure.classify_query_id("") == "missing"
      and measure.classify_query_id("Q7") == "qnn"
      and measure.classify_query_id("Mermaid known gaps") == "label",
      "классификатор query_id: qnn / named / missing / label")
DBQ = TMP / "qid.sqlite"
ctrlq = make_ctrl(DBQ)
set_env()
telq = Telemetry(ctrlq, tool="selftest", agent="Probe")
telq.record(call_rec(op="symbol", phase="P1", query_id="Q01",
                     accepted=1, exit_code=0))
telq.record(call_rec(op="symbol", phase="P1", query_id="-",
                     accepted=1, exit_code=0))
telq.record(call_rec(op="symbol", phase="P1", query_id="Mermaid known gaps",
                     accepted=1, exit_code=0))
sq = telq.summary()
check(sq["journal_completeness"] == 1.0,
      "telemetry: полнота 1.0 при тех же трёх строках", str(sq["journal_completeness"]))
check(sq["query_id_conformance"] == 0.3333 and sq["query_id_missing"] == 1
      and sq["query_id_labels"] == {"Mermaid known gaps": 1},
      "telemetry: query_id_conformance отдельно, свободная метка в перечне",
      str((sq["query_id_conformance"], sq["query_id_missing"], sq["query_id_labels"])))
check(any("Mermaid known gaps" in w for w in sq.get("query_id_warnings") or [])
      and any("не назван" in w for w in sq.get("query_id_warnings") or []),
      "предупреждения называют «-» и свободный текст",
      str(sq.get("query_id_warnings")))
ctrlq.conn.close()

print()
print("=" * 78)
print("10. replaces-flag-requires-span: ПУСТОЙ ОТВЕТ НЕ ЗАМЕНА")
print("=" * 78)
DBR = TMP / "rep.sqlite"
ctrlr = make_ctrl(DBR)
telr = Telemetry(ctrlr, tool="selftest", agent="Probe")
telr.record(call_rec(op="references", found=False, fact_count=0,
                     facts_with_span=0, result_chars=2))
telr.record(call_rec(op="symbol", found=True, fact_count=1,
                     facts_with_span=1, result_chars=1000))
telr.record(call_rec(op="references", found=True, fact_count=2,
                     facts_with_span=0, result_chars=50))
telr.record(call_rec(op="repo_map", found=True, fact_count=1,
                     facts_with_span=1, result_chars=500))
rep_rows = [(r["op"], r["replaces"], r["replaces_claimed"])
            for r in ctrlr.conn.execute("SELECT op, replaces, replaces_claimed"
                                        " FROM usage_call ORDER BY id")]
check(rep_rows == [("references", 0, 1), ("symbol", 1, 1),
                   ("references", 0, 1), ("repo_map", 0, 0)],
      "replaces=1 только при найденном факте со span; claimed хранится отдельно",
      str(rep_rows))
sr = telr.summary()
check(sr["replaces_claimed"] == 3 and sr["replaces_verified"] == 1,
      "usage: заявлено 3, подтверждено 1",
      f"{sr.get('replaces_claimed')} / {sr.get('replaces_verified')}")
check(sr["replacing_output_chars"] == 1000
      and sr["replacing_output_chars_claimed"] == 1052,
      "replacing_output_chars — только проверенные (1000); заявленные 1052",
      f"{sr.get('replacing_output_chars')} / {sr.get('replacing_output_chars_claimed')}")
check("facts_with_span > 0" in str(sr.get("replacing_output_chars_formula")),
      "формула replacing_output_chars названа over verified",
      str(sr.get("replacing_output_chars_formula")))
check(sr["saved_calls"] == 1, "saved_calls = 1 (пустые не считаются)",
      str(sr["saved_calls"]))
ctrlr.conn.close()
FIX_DB = (REPO / ".work" / "ab-mdviewer-compare" / "round2" / "data"
          / "ab_audit_fixture" / "B" / "control.sqlite")
if FIX_DB.exists():
    cp = TMP / "fixture_usage.sqlite"
    shutil.copyfile(FIX_DB, cp)
    ctrlf = make_ctrl(cp)
    telf = Telemetry.for_reading(ctrlf)
    sf = telf.summary()
    check(sf["replaces_verified"] == 26 and sf["replaces_claimed"] == 29,
          "фикстура круга 2: 26 проверенных из 29 заявленных",
          f"{sf.get('replaces_verified')} / {sf.get('replaces_claimed')}")
    check(sf["replacing_output_chars"] == 73953
          and sf["replacing_output_chars_claimed"] == 73959,
          "фикстура: replacing_output_chars 73 953 (пустые references не в счётчике)",
          f"{sf.get('replacing_output_chars')} / {sf.get('replacing_output_chars_claimed')}")
    ctrlf.conn.close()

print()
print("=" * 78)
print("11. ab_audit: NULL ТОКЕНЫ И РУКА БЕЗ MEASURE (NOT_APPLICABLE)")
print("=" * 78)
FIXNA = TMP / "fixture-na"
make_arm(FIXNA, "A", summary={"calls_total": 63, "chars_total": 187807,
                               "tokens_total": None})
make_arm(FIXNA, "B", summary={"calls_total": 3, "chars_total": 300,
                               "tokens_total": None})
(FIXNA / "A" / "measure.jsonl").unlink()
(FIXNA / "A" / "control.sqlite").unlink()
(FIXNA / "A" / "metrics.json").write_text(
    json.dumps({"ragraf": {"enabled": False, "calls": 0}}), encoding="utf-8")
res_na = ab_audit.audit_fixture(FIXNA)
check(res_na["ok"] is True,
      "A без measure + B возвращает ok", json.dumps(res_na, ensure_ascii=False)[:400])
arm_a = next(a for a in res_na["arms"] if a["arm"] == "A")
arm_b = next(a for a in res_na["arms"] if a["arm"] == "B")
check(arm_a.get("not_applicable") is True and arm_a["ok"] is True
      and "без RAGRAF" in str(arm_a.get("reason")),
      "A = not_applicable с причиной (рука без RAGRAF)", str(arm_a.get("reason")))
check(arm_b["ok"] is True and arm_b.get("not_applicable") is False,
      "B = ok при tokens_total=null (не назван, не TypeError)",
      str(arm_b.get("findings")))
check(res_na["applicable"] == ["B"]
      and [x["arm"] for x in res_na["not_applicable"]] == ["A"],
      "отчёт называет применимые и not_applicable руки",
      str((res_na.get("applicable"), res_na.get("not_applicable"))))
# Приманка: metrics.json заявляет RAGRAF, а measure.jsonl нет.
(FIXNA / "A" / "metrics.json").write_text(
    json.dumps({"ragraf": {"enabled": True, "calls": 5}}), encoding="utf-8")
arm_claim = ab_audit.audit_arm(FIXNA / "A")
check(arm_claim["ok"] is False
      and any("measure.jsonl" in f for f in arm_claim["findings"]),
      "metrics.json заявляет RAGRAF при отсутствии measure.jsonl — находка",
      str(arm_claim["findings"]))
# И отдельный B с tokens_total=null в сводке: audit_arm не падает.
res_null = ab_audit.audit_arm(FIXNA / "B")
check(res_null["ok"] is True, "summary.tokens_total=null не роняет гейт",
      str(res_null["findings"]))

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
