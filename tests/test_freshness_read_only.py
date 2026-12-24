"""Проверка: freshness по умолчанию только читает; переиндексация — явный флаг.

Дефект замера A/B MD.Viewer.Windows (23.12.2026): `freshness --force` внутри
вызова переиндексировал корпус (7–12 с), менял ревизию (rev-0004→5→6) и ломал
R3 аудита (rev_before == rev_after у диагностического вызова).

Проверяется:
  1. op_freshness() без флага: stale=True, read_only=True, reindexed=False,
     rev_history не растёт, ревизия не меняется, длится < 1 с, есть причина
     stale_reason и рекомендация;
  2. op_freshness(reindex=True): переиндексация выполнена, в ответе
     reindex_seconds и rev_change (rev_before/rev_after);
  3. CLI `query freshness` без флага не меняет rev_history; с
     `--force --reindex` — меняет;
  4. в A/B-режиме явная переиндексация пишет событие `freshness_reindex` в
     measure.jsonl с phase/query_id.
"""

from __future__ import annotations

import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-fresh-state-"))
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


def make_project(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    for i in range(4):
        (root / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                 encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="freshcheck",
                                config_path=root / "freshcheck.yaml")
    t = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(t, encoding="utf-8", newline="\n")
    return cfg_path


def rev_count(cfg) -> int:
    ctrl = ControlStore(cfg)
    try:
        return int(ctrl.conn.execute("SELECT COUNT(*) FROM rev_history").fetchone()[0])
    finally:
        ctrl.conn.close()


def rev_now(cfg) -> str:
    return str(json.loads(Path(cfg.rev_file).read_text(encoding="utf-8")).get("rev_id") or "")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_fresh_"))
    saved = {k: os.environ.get(k) for k in ("RAGRAF_MEASURE", "RAGRAF_PHASE",
                                            "RAGRAF_QUERY_ID")}
    try:
        print("=" * 78)
        print("0. ПОДПИСЬ: auto_reindex ПО УМОЛЧАНИЮ FALSE")
        print("=" * 78)
        sig = inspect.signature(Facade.op_freshness)
        default = sig.parameters["auto_reindex"].default
        check(default is False, "op_freshness(auto_reindex=False) по умолчанию",
              str(default))

        cfg_path = make_project(tmp / "proj")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус собран", str(rep.notes))
        # Меняем корпус — индекс становится устаревшим.
        (tmp / "proj" / "src" / "m0.php").write_text(
            PHP % {"i": 0} + "function extra() { return 1; }\n",
            encoding="utf-8", newline="\n")

        print("\n" + "=" * 78)
        print("1. БЕЗ ФЛАГА: ТОЛЬКО ЧТЕНИЕ, ПРИЧИНА И РЕКОМЕНДАЦИЯ, < 1 с")
        print("=" * 78)
        before_n = rev_count(cfg)
        before_rev = rev_now(cfg)
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        t0 = time.perf_counter()
        try:
            d = fc.op_freshness(force=True)
        finally:
            fc.close()
        elapsed = time.perf_counter() - t0
        r = d.get("result") or {}
        check(r.get("stale") is True, "stale=True (корпус изменён)", str(r.get("stale")))
        check(r.get("read_only") is True, "read_only=True", str(r.get("read_only")))
        check(r.get("reindexed") is False, "reindexed=False", str(r.get("reindexed")))
        check(rev_count(cfg) == before_n and rev_now(cfg) == before_rev,
              "rev_history и активная ревизия не изменились",
              f"{before_n}->{rev_count(cfg)}, {before_rev}->{rev_now(cfg)}")
        check(elapsed < 1.0, "вызов без флага короче 1 с", f"{elapsed:.3f} с")
        check(bool(r.get("stale_reason")), "причина устаревания названа",
              str(r.get("stale_reason")))
        check("--reindex" in str(r.get("recommendation") or ""),
              "рекомендация называет явный флаг", str(r.get("recommendation")))

        print("\n" + "=" * 78)
        print("2. ЯВНЫЙ ФЛАГ: ПЕРЕИНДЕКСАЦИЯ, reindex_seconds И rev_change")
        print("=" * 78)
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            d2 = fc.op_freshness(force=True, reindex=True)
        finally:
            fc.close()
        r2 = d2.get("result") or {}
        check(r2.get("read_only") is False, "read_only=False при --reindex")
        check(r2.get("reindexed") is True, "reindexed=True", str(r2.get("reindexed")))
        check(r2.get("rev_change") is True, "rev_change=True",
              f"{r2.get('rev_before')} -> {r2.get('rev_after')}")
        check("reindex_seconds" in r2 and float(r2["reindex_seconds"]) >= 0.0,
              "reindex_seconds записан", str(r2.get("reindex_seconds")))
        check(rev_count(cfg) == before_n + 1, "rev_history вырос на одну ревизию",
              f"{before_n} -> {rev_count(cfg)}")

        print("\n" + "=" * 78)
        print("3. CLI: БЕЗ ФЛАГА НЕ МЕНЯЕТ, С --reindex МЕНЯЕТ")
        print("=" * 78)
        # Снова делаем корпус устаревшим.
        (tmp / "proj" / "src" / "m1.php").write_text(
            PHP % {"i": 1} + "function again() { return 2; }\n",
            encoding="utf-8", newline="\n")
        n_cli = rev_count(cfg)
        cli = [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg_path),
               "query", "freshness", "--force"]
        env = {**os.environ, "RAGRAF_MEASURE": "", "RAGRAF_PHASE": "",
               "RAGRAF_QUERY_ID": ""}
        env.pop("RAGRAF_MEASURE", None)
        env.pop("RAGRAF_PHASE", None)
        env.pop("RAGRAF_QUERY_ID", None)
        proc = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=180, cwd=str(REPO), env=env)
        out = (proc.stdout or "") + (proc.stderr or "")
        check(proc.returncode == 0, "CLI freshness без флага выполнен", out[:200])
        check(rev_count(cfg) == n_cli, "CLI без флага rev_history не изменил",
              f"{n_cli} -> {rev_count(cfg)}")
        check("read_only" in out and '"read_only": true' in out.replace("'", '"'),
              "CLI-ответ помечен read_only", out[-300:])
        proc2 = subprocess.run(cli + ["--reindex"], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=240,
                               cwd=str(REPO), env=env)
        out2 = (proc2.stdout or "") + (proc2.stderr or "")
        check(proc2.returncode == 0, "CLI freshness --reindex выполнен", out2[:200])
        check(rev_count(cfg) == n_cli + 1, "CLI с --reindex добавил ревизию",
              f"{n_cli} -> {rev_count(cfg)}")
        check("reindex_seconds" in out2,
              "CLI-ответ с --reindex несёт reindex_seconds", out2[-300:])

        print("\n" + "=" * 78)
        print("4. A/B-РЕЖИМ: ЯВНАЯ ПЕРЕИНДЕКСАЦИЯ ПИШЕТСЯ В measure.jsonl")
        print("=" * 78)
        (tmp / "proj" / "src" / "m2.php").write_text(
            PHP % {"i": 2} + "function third() { return 3; }\n",
            encoding="utf-8", newline="\n")
        measure_file = tmp / "measure.jsonl"
        os.environ["RAGRAF_MEASURE"] = str(measure_file)
        os.environ["RAGRAF_PHASE"] = "1"
        os.environ["RAGRAF_QUERY_ID"] = "q-1"
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            d4 = fc.op_freshness(force=True, reindex=True)
        finally:
            fc.close()
        check((d4.get("result") or {}).get("reindexed") is True,
              "в A/B явная переиндексация выполнена")
        lines = [json.loads(ln) for ln in measure_file.read_text(
            encoding="utf-8").splitlines() if ln.strip()] if measure_file.exists() else []
        ev = [x for x in lines if x.get("op") == "freshness_reindex"]
        check(bool(ev), "событие freshness_reindex в measure.jsonl",
              str([x.get("op") for x in lines]))
        check(bool(ev) and ev[0].get("phase") == "1"
              and ev[0].get("query_id") == "q-1",
              "событие несёт phase и query_id", str(ev[:1])[:200])
        check(bool(ev) and bool(ev[0].get("rev"))
              and ev[0].get("rev") == (d4.get("result") or {}).get("rev_after"),
              "событие несёт новую ревизию (rev)",
              str((ev[0].get("rev") if ev else "", (d4.get("result") or {}).get("rev_after"))))
        check(bool(ev) and float(ev[0].get("ms") or 0) >= 0.0
              and "args_digest" in (ev[0] if ev else {}),
              "событие записано полностью (ms, args_digest)",
              str(ev[:1])[:200])
        # В событии payload не хранится (только chars/tokens) — ревизии есть в
        # журнале usage_call и в rev_change ответа; проверяем, что запись есть.
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
