"""Проверка: `usage --agent` — однозначный фильтр, алиас и явная ошибка.

Дефект замера A/B MD.Viewer.Windows: агент записал «RAGRAF usage не принимает
--agent-name в этой сборке» и «CLI usage --agent неоднозначен» — рядом стоят
--agent-id/--agent-name/--agent-body из skill_export, а справка не называет
пример и не подсказывает алиас.

Проверяется:
  1. справка `usage --help` называет пример `usage --agent AutoClaw` и алиас
     --agent-name;
  2. `usage --agent AutoClaw --json` — чистый JSON и только строки AutoClaw;
  3. алиас `--agent-name` работает так же; имя без учёта регистра находит
     настоящего агента;
  4. неизвестное имя — код 2 и подсказка с известными агентами, а не нули.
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

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-usage-filter-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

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


def rec(op: str = "search") -> CallRecord:
    return CallRecord(op=op, rev_id="r1", capability="full", duration_ms=5.0,
                      found=True, fact_count=2, facts_with_span=2,
                      result_chars=100, error=None, tool="cli",
                      arg_hash="", arg_digest="")


def run_cli(cfg_path: Path, *args: str, cwd: Path) -> subprocess.CompletedProcess:
    env = {**os.environ}
    for key in ("RAGRAF_MEASURE", "RAGRAF_PHASE", "RAGRAF_QUERY_ID", "RAGRAF_GATE_TEST"):
        env.pop(key, None)
    return subprocess.run(
        [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg_path),
         *args], capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=180, cwd=str(cwd), env=env)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_usage_filter_"))
    try:
        print("=" * 78)
        print("1. СПРАВКА: ПРИМЕР --agent И АЛИАС --agent-name")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(4):
            (proj / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(proj, project="usagefilter",
                                    config_path=proj / "usagefilter.yaml")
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
        help_run = run_cli(cfg_path, "usage", "--help", cwd=REPO)
        hout = " ".join(((help_run.stdout or "") + (help_run.stderr or "")).split())
        check("usage --agent AutoClaw" in hout,
              "справка называет пример --agent AutoClaw", hout[-500:])
        check("--agent-name" in hout, "справка называет алиас --agent-name",
              hout[-500:])

        print("\n" + "=" * 78)
        print("2. ФИЛЬТР: --agent AutoClaw --json → ТОЛЬКО ЕГО СТРОКИ")
        print("=" * 78)
        ctrl = ControlStore(cfg)
        try:
            tel_ac = Telemetry(ctrl, tool="cli", agent="AutoClaw",
                               agent_kind="autoclaw", task="t-ac")
            tel_ac.record(rec("search"))
            tel_ac.record(rec("code"))
            tel_sa = Telemetry(ctrl, tool="mcp", agent="SagaAI",
                               agent_kind="external", task="t-sa")
            tel_sa.record(rec("symbol"))
            tel_other = Telemetry(ctrl, tool="cli", agent="RdpAudit",
                                  agent_kind="external", task="t-rd")
            tel_other.record(rec("callers"))
        finally:
            ctrl.conn.close()
        proc = run_cli(cfg_path, "usage", "--agent", "AutoClaw", "--json", cwd=REPO)
        out = (proc.stdout or "").strip()
        check(proc.returncode == 0, "usage --agent AutoClaw --json код 0",
              (proc.stderr or "")[:200])
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
        check(bool(data), "вывод — чистый JSON без префиксов", out[:200])
        agents = [str(r.get("agent")) for r in data.get("by_agent") or []]
        check(agents == ["AutoClaw"], "в by_agent только AutoClaw", str(agents))
        check(data.get("calls_total") == 2, "calls_total = 2 (только AutoClaw)",
              str(data.get("calls_total")))
        check("SagaAI" not in out and "RdpAudit" not in out,
              "строки чужих агентов не попали в вывод")

        print("\n" + "=" * 78)
        print("3. АЛИАС --agent-name И РЕГИСТР")
        print("=" * 78)
        proc_alias = run_cli(cfg_path, "usage", "--agent-name", "AutoClaw", "--json",
                             cwd=REPO)
        data_alias = {}
        try:
            data_alias = json.loads((proc_alias.stdout or "").strip())
        except ValueError:
            pass
        check(proc_alias.returncode == 0
              and data_alias.get("calls_total") == 2,
              "--agent-name работает как --agent",
              (proc_alias.stderr or "")[:200])
        proc_low = run_cli(cfg_path, "usage", "--agent", "autoclaw", "--json", cwd=REPO)
        data_low = {}
        try:
            data_low = json.loads((proc_low.stdout or "").strip())
        except ValueError:
            pass
        check(proc_low.returncode == 0 and data_low.get("calls_total") == 2
              and [str(r.get("agent")) for r in data_low.get("by_agent") or []] == ["AutoClaw"],
              "имя без учёта регистра находит настоящего агента",
              (proc_low.stderr or "")[:200])

        print("\n" + "=" * 78)
        print("4. НЕИЗВЕСТНОЕ ИМЯ: КОД 2 И ПОДСКАЗКА, А НЕ НУЛИ")
        print("=" * 78)
        proc_bad = run_cli(cfg_path, "usage", "--agent", "Nobody", "--json", cwd=REPO)
        err = (proc_bad.stderr or "")
        check(proc_bad.returncode == 2, "код возврата 2 (ошибка использования)",
              str(proc_bad.returncode))
        check("не найден в журнале" in err and "AutoClaw" in err,
              "названо, что имени нет, и перечислены известные", err[:300])
        check("--agent-name" in err and "--agent-kind" in err,
              "подсказка называет алиас и фильтр семейства", err[:400])
        check(not (proc_bad.stdout or "").strip().startswith("{"),
              "JSON-строк с нулями не выдано", (proc_bad.stdout or "")[:120])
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
