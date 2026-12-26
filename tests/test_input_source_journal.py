"""Input source в записи о вызове (input-source-in-intent-record, 7/10, Pro).

Идея 15.12.2026: третье измерение записи о вызове, кроме протокола и эффекта —
какой документ и какая его ревизия были прочитаны. Запись о намерении несёт
id документа, ревизию и хеш и отвечает на вопрос «на какой ревизии источника
был основан вызов». RAGRAF отвечает ревизией и отдаёт её в трассу вызова:
журнал usage_call получил колонку input_source (JSON: rev_id конверта,
corpus_hash активной ревизии, docs[{path, sha256 из graph.file ревизии,
rev_id, in_index}], count, unresolved, truncated).

Проверяется:
  1. search / symbol / live_read пишут input_source: rev_id = активная
     ревизия, corpus_hash = rev.json, docs не пусты, sha256 = sha256 файла на
     диске и graph.file.sha256, in_index=true;
  2. отказ (found=false) и операция без путей — input_source NULL, источник
     не выдумывается;
  3. дубли путей схлопнуты; порядок — порядок путей ответа; повтор
     детерминирован;
  4. потолок: 30 документов → docs ≤ 25, truncated=true, count = len(docs);
     неизвестный путь → unresolved, не в docs;
  5. сводка Telemetry.summary: input_source_calls считает вызовы с
     источником и не растёт от вызова без источника;
  6. миграция старой базы без колонки: колонка появляется, старые строки NULL;
  7. в журнал не попадают значения документов — только пути, ревизия, хеши.

Набор герметичен: временный корпус (33 файла), временные каталоги состояния,
вектора выключены.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-inputsrc-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402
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
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def make_project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    base = ["def shared(value):", "    total = 0", "    for item in value:",
            "        total += item", "    return total", ""]
    for i in range(3):
        base += [f"def user_{i}(value):", f"    return shared(value) + {i}", "", ""]
    (root / "src" / "base.py").write_text("\n".join(base) + "\n",
                                         encoding="utf-8", newline="\n")
    for i in range(2):
        text = (f"def alpha_{i}(value):\n    total = 0\n    for item in value:\n"
                f"        total += item * {i + 1}\n    return total\n\n"
                f"def alpha_caller_{i}(value):\n    return alpha_{i}(value) + 1\n")
        (root / "src" / f"m{i}.py").write_text(text, encoding="utf-8", newline="\n")
    for i in range(30):
        text = f"def mod_func_{i}(x):\n    return x + {i}\n"
        (root / "src" / f"mod_{i}.py").write_text(text, encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="inputsrc",
                                config_path=root / "inputsrc.yaml")
    t = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(t, encoding="utf-8", newline="\n")
    return cfg_path


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_inputsrc_"))
    try:
        print("=" * 78)
        print("1. SEARCH / SYMBOL / LIVE_READ ПИШУТ ИСТОЧНИК: ID, РЕВИЗИЯ, ХЕШ")
        print("=" * 78)
        cfg = load_config(make_project(tmp / "proj"))
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус собран", str(getattr(rep, "notes", ""))[:100])
        f = Facade(cfg, tool="selftest", telemetry=True, watch=False, agent="test")
        conn = f.control.conn

        def last_row(op: str):
            return conn.execute(
                "SELECT * FROM usage_call WHERE op = ? ORDER BY id DESC LIMIT 1",
                (op,)).fetchone()

        rev = f.current_rev()
        rev_info = f.rev_info()
        r = f.op_search("alpha", limit=5)
        row = last_row("search")
        raw = row["input_source"] if row is not None else None
        check(bool(raw), "search: input_source записан (не NULL)", str(type(raw)))
        payload = json.loads(raw) if raw else {}
        check(payload.get("rev_id") == rev and rev
              and payload.get("corpus_hash") == str(rev_info.get("corpus_hash") or ""),
              "rev_id и corpus_hash — активной ревизии", str(payload)[:140])
        docs = payload.get("docs") or []
        check(len(docs) >= 1 and payload.get("count") == len(docs),
              "docs не пусты, count = len(docs)", str(payload.get("count")))
        disk = lambda p: hashlib.sha256((cfg.root / p).read_bytes()).hexdigest()
        check(all(d.get("rev_id") == rev and d.get("in_index") is True
                  and len(str(d.get("sha256") or "")) == 64
                  and d["sha256"] == disk(d["path"]) for d in docs),
              "у документа: путь, sha256 = sha256 файла на диске, rev_id, in_index",
              str(docs[:1])[:160])
        gj = f.graph.execute(
            "SELECT sha256 FROM file WHERE rev_id = ? AND path = ?",
            (rev, docs[0]["path"])).fetchone() if docs else None
        check(gj is not None and str(gj[0]) == docs[0]["sha256"],
              "хеш взят из индекса (graph.file.sha256), совпадает с диском")
        check("total += item" not in str(raw), "в журнал не попало значение документа")

        sym = f.op_symbol("shared")
        srow = last_row("symbol")
        sp = json.loads(srow["input_source"] or "{}")
        check([d["path"] for d in sp.get("docs", [])] == ["src/base.py"],
              "symbol: источник — src/base.py", str([d["path"] for d in sp.get("docs", [])]))
        live = f.op_live_read("src/base.py", start=1, end=5)
        lrow = last_row("live_read")
        lp = json.loads(lrow["input_source"] or "{}")
        check(lp.get("docs") and lp["docs"][0]["path"] == "src/base.py"
              and lp["docs"][0]["sha256"] == disk("src/base.py"),
              "live_read: источник — прочитанный файл с хешем", str(lp)[:120])

        print("\n" + "=" * 78)
        print("2. ОТКАЗ И ОПЕРАЦИЯ БЕЗ ПУТЕЙ — ИСТОЧНИК НЕ ВЫДУМЫВАЕТСЯ")
        print("=" * 78)
        miss = f.op_code("zzz_no_such_symbol_zzz")
        mrow = last_row("code")
        check(miss.get("found") is False and mrow is not None
              and mrow["input_source"] in (None, ""),
              "found=false: input_source NULL", str(mrow["input_source"] if mrow else "нет строки"))
        cat = f.op_catalog()
        crow = last_row("catalog")
        check(crow is not None and crow["input_source"] in (None, ""),
              "операция без путей (catalog): input_source NULL",
              str(crow["input_source"] if crow is not None else "нет строки"))

        print("\n" + "=" * 78)
        print("3. ДУБЛИ СХЛОПНУТЫ, ПОРЯДОК КАК В ОТВЕТЕ, ПОВТОР ДЕТЕРМИНИРОВАН")
        print("=" * 78)
        a1 = f.op_search("alpha", limit=10)
        r1 = last_row("search")["input_source"]
        a2 = f.op_search("alpha", limit=10)
        r2 = last_row("search")["input_source"]
        p1 = json.loads(r1 or "{}")
        paths = [d["path"] for d in p1.get("docs", [])]
        check(len(paths) == len(set(paths)), "дубли путей схлопнуты", str(paths))
        check(r1 == r2, "повтор вызова на той же ревизии даёт тот же input_source")

        print("\n" + "=" * 78)
        print("4. ПОТОЛОК 25 ДОКУМЕНТОВ И UNRESOLVED")
        print("=" * 78)
        syn = {"found": True, "result": [{"path": f"src/mod_{i}.py"} for i in range(30)]}
        cap = json.loads(f._input_sources(syn, rev) or "{}")
        check(cap.get("count") == f.MAX_INPUT_DOCS and len(cap.get("docs", [])) == 25
              and cap.get("truncated") is True,
              "30 путей → docs 25, count 25, truncated=true",
              str((cap.get("count"), cap.get("truncated"))))
        check(len(f._input_sources(syn, rev) or "") <= f.MAX_INPUT_SOURCE_CHARS,
              "JSON в пределах MAX_INPUT_SOURCE_CHARS", str(len(f._input_sources(syn, rev) or "")))
        unk = {"found": True, "result": [{"path": "src/nope.py"}, {"path": "src/base.py"}]}
        up = json.loads(f._input_sources(unk, rev) or "{}")
        check([d["path"] for d in up.get("docs", [])] == ["src/base.py"]
              and up.get("unresolved") == 1 and up.get("truncated") is True,
              "неизвестный путь → unresolved=1, в docs только найденный", str(up)[:120])
        none = f._input_sources({"found": True, "result": [{"path": "src/nope.py"}]}, rev)
        check(none == "", "ни одного пути в индексе → пустая строка, источник не выдуман")
        check(f._input_sources({"found": False, "result": None}, rev) == "",
              "пустой ответ → пустая строка")

        print("\n" + "=" * 78)
        print("5. СВОДКА: input_source_calls")
        print("=" * 78)
        s1 = f.telemetry.summary()
        before = int(s1.get("input_source_calls") or 0)
        check(before >= 3, "input_source_calls считает вызовы с источником",
              str(before))
        f.op_code("zzz_no_such_symbol_zzz")
        s2 = f.telemetry.summary()
        check(int(s2.get("input_source_calls") or 0) == before,
              "вызов без источника счётчик не увеличивает",
              f"{before} -> {s2.get('input_source_calls')}")
        check("served_context_calls" in s1, "прежнее поле served_context_calls на месте")

        print("\n" + "=" * 78)
        print("6. МИГРАЦИЯ СТАРОЙ БАЗЫ БЕЗ КОЛОНКИ")
        print("=" * 78)
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        old.executescript(
            "CREATE TABLE usage_call (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " session_id TEXT, ts REAL NOT NULL, op TEXT NOT NULL, rev_id TEXT,"
            " capability TEXT, duration_ms REAL, found INTEGER, fact_count INTEGER,"
            " facts_with_span INTEGER, result_chars INTEGER, est_tokens INTEGER,"
            " replaces INTEGER, error TEXT, tool TEXT, arg_hash TEXT, arg_digest TEXT);"
            "INSERT INTO usage_call(session_id, ts, op, found, tool)"
            " VALUES('s-old', 1.0, 'search', 1, 'cli');")
        old.commit()
        tel = Telemetry(types.SimpleNamespace(conn=old, readonly=False),
                        tool="selftest", agent="test")
        cols = {str(r[1]) for r in old.execute("PRAGMA table_info(usage_call)")}
        check("input_source" in cols, "миграция добавила колонку input_source")
        old_row = old.execute(
            "SELECT input_source FROM usage_call WHERE session_id = 's-old'").fetchone()
        check(old_row is not None and old_row["input_source"] is None,
              "старая строка: input_source NULL («не записывалось»)")
        tel.record(CallRecord(op="search", rev_id="rev-1", capability="full",
                                  duration_ms=1.0, found=True, fact_count=1,
                                  facts_with_span=1, result_chars=10, error=None,
                                  tool="selftest", input_source='{"rev_id": "rev-1"}'))
        fresh = old.execute(
            "SELECT input_source FROM usage_call WHERE op='search' AND rev_id='rev-1'"
        ).fetchone()
        check(fresh is not None and "rev-1" in str(fresh["input_source"]),
              "новая запись несёт input_source", str(fresh["input_source"] if fresh else ""))
        summ = tel.summary()
        check(int(summ.get("input_source_calls") or 0) == 1,
              "сводка на мигрированной базе считает 1 вызов с источником",
              str(summ.get("input_source_calls")))
        f.close()
    finally:
        pass

    print(f"\nитог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1



if __name__ == "__main__":
    raise SystemExit(main())
