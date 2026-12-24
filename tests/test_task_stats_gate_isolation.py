"""Проверка: решения тестовых сессий гейта не подмешиваются в task_stats.

Дефект замера A/B MD.Viewer.Windows: task_stats подмешивал 63 решения
тестовых сессий (`test-cli-plugin`, `ragraf-preflight`, `t-1`, `t-3`) —
`index_unused_warn` 35, `stale_index` 28, — хотя вызовов гейта у задачи не было.

Проверяется:
  1. is_test_session: переменная RAGRAF_GATE_TEST и известные имена сессий;
  2. тестовая сессия пишет свои решения в `counters_test`, рабочие — в
     `counters`;
  3. task_stats: задача без вызовов гейта → decisions_for_task=0, даже когда в
     состоянии есть тестовые и чужие решения; решение своего корня с меткой
     задачи считается (1), решение чужого корня и тестовое — нет;
  4. старый журнал с общими счётчиками отделяет тестовые при открытии;
  5. отчёт называет тестовые сессии отдельной строкой.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-gate-iso-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
GATE_FILE = _STATE / "gate_state.json"
os.environ["RAGRAF_GATE_STATE"] = str(GATE_FILE)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import gate as gate_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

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


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_iso_"))
    saved_env = os.environ.get("RAGRAF_GATE_TEST")
    try:
        print("=" * 78)
        print("1. is_test_session: ИМЯ СЕССИИ И ПЕРЕМЕННАЯ ОКРУЖЕНИЯ")
        print("=" * 78)
        os.environ.pop("RAGRAF_GATE_TEST", None)
        for sid in ("test-cli-plugin", "ragraf-preflight", "t-1", "t-3"):
            check(gate_mod.is_test_session(sid), f"{sid} — тестовая сессия", sid)
        check(not gate_mod.is_test_session("sess-real") and
              not gate_mod.is_test_session("hook-test"),
              "обычные сессии — не тестовые")
        os.environ["RAGRAF_GATE_TEST"] = "1"
        check(gate_mod.is_test_session("любая-сессия"),
              "RAGRAF_GATE_TEST=1 делает сессию тестовой")
        os.environ.pop("RAGRAF_GATE_TEST", None)
        check(not gate_mod.is_test_session("любая-сессия"),
              "без переменной имя не тестовое")

        print("\n" + "=" * 78)
        print("2. СЧЁТЧИКИ РАБОЧИХ И ТЕСТОВЫХ РЕШЕНИЙ РАЗДЕЛЕНЫ")
        print("=" * 78)
        st = gate_mod.state()
        d = gate_mod.GateDecision("allow", "index_unused_warn", "нет вызова индекса", "", {})
        st.note_decision(d, {"tool": "Grep", "kind": "file_search", "root": "/proj/a"},
                         session_id="sess-real", task="задача-Гейт")
        st.note_decision(d, {"tool": "Grep", "kind": "file_search", "root": "/proj/a"},
                         session_id="test-cli-plugin", task="задача-Гейт")
        st.note_decision(d, {"tool": "Grep", "kind": "file_search", "root": "/proj/a"},
                         session_id="t-1", task="t-1")
        summary = gate_mod.state().summary(limit=100)
        check(int(summary["counters"].get("total") or 0) == 1,
              "рабочий счётчик: всего 1", str(summary["counters"]))
        check(int(summary["counters_test"].get("total") or 0) == 2,
              "тестовый счётчик: всего 2", str(summary["counters_test"]))
        check(int(summary["counters_test"].get("allow") or 0) == 2,
              "тестовый счётчик: allow 2", str(summary["counters_test"]))
        check(int(summary.get("sessions_test") or 0) >= 2,
              "число тестовых сессий названо", str(summary.get("sessions_test")))

        print("\n" + "=" * 78)
        print("3. task_stats: ТЕСТОВЫЕ И ЧУЖИЕ РЕШЕНИЯ НЕ СЧИТАЮТСЯ")
        print("=" * 78)
        root = tmp / "proj"
        (root / "src").mkdir(parents=True)
        for i in range(4):
            (root / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(root, project="isocheck",
                                    config_path=root / "isocheck.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "временный корпус собран", str(rep.notes))
        st2 = gate_mod.state()
        st2.set_current_task("задача-Гейт", root=str(cfg.root))
        st2.note_decision(d, {"tool": "Grep", "kind": "file_search",
                              "root": str(cfg.root)},
                          session_id="sess-real", task="задача-Гейт")
        st2.note_decision(d, {"tool": "Grep", "kind": "file_search",
                              "root": "/другой/корень"},
                          session_id="sess-real2", task="задача-Гейт")
        st2.note_decision(d, {"tool": "Grep", "kind": "file_search",
                              "root": str(cfg.root)},
                          session_id="test-cli-plugin", task="задача-Гейт")
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            stats = fc.op_task_stats()
            no_gate = fc.op_task_stats(task="задача-Без-Гейта")
        finally:
            fc.close()
        fig = (stats.get("result") or {}).get("figures") or {}
        gate_fig = fig.get("gate") or {}
        check(fig.get("task") == "задача-Гейт", "метка задачи взята из состояния",
              str(fig.get("task")))
        check(gate_fig.get("decisions_for_task") == 1,
              "решений по задаче 1 (чужой корень и тестовая сессия отсеяны)",
              str(gate_fig))
        check(int((gate_fig.get("counters") or {}).get("total") or 0) >= 1,
              "счётчик рабочих решений назван", str(gate_fig.get("counters")))
        check(int((gate_fig.get("counters_test") or {}).get("total") or 0) == 3,
              "тестовые счётчики отдельно (3)", str(gate_fig.get("counters_test")))
        md = (stats.get("result") or {}).get("markdown") or ""
        check("тестовые сессии — отдельно" in md,
              "отчёт называет тестовые сессии отдельной строкой",
              [ln for ln in md.splitlines() if "тестов" in ln][:2])
        fig0 = (no_gate.get("result") or {}).get("figures") or {}
        check((fig0.get("gate") or {}).get("decisions_for_task") == 0,
              "для задачи без вызовов гейта decisions_for_task=0",
              str(fig0.get("gate")))

        print("\n" + "=" * 78)
        print("4. СТАРЫЙ ЖУРНАЛ: ТЕСТОВЫЕ СЧЁТЧИКИ ОТДЕЛЯЮТСЯ ПРИ ОТКРЫТИИ")
        print("=" * 78)
        import json  # noqa: PLC0415

        old = tmp / "old_state.json"
        decisions = [
            {"ts": time.time(), "session_id": "test-cli-plugin", "task": "test-cli-plugin",
             "tool": "Grep", "kind": "file_search", "verdict": "allow",
             "rule": "index_unused_warn", "reason": "", "arg_digest": "x"},
            {"ts": time.time(), "session_id": "t-1", "task": "t-1", "tool": "Grep",
             "kind": "file_search", "verdict": "allow", "rule": "stale_index",
             "reason": "", "arg_digest": "y"},
            {"ts": time.time(), "session_id": "ragraf-preflight",
             "task": "ragraf-preflight", "tool": "Grep", "kind": "file_search",
             "verdict": "allow", "rule": "index_unused_warn", "reason": "",
             "arg_digest": "z"},
        ]
        old.write_text(json.dumps({
            "sessions": {}, "decisions": decisions,
            "counters": {"allow": 3, "total": 3},
        }), encoding="utf-8", newline="\n")
        legacy = gate_mod.GateState(old)
        summ = legacy.summary(limit=10)
        check(int((summ["counters"] or {}).get("total") or 0) == 0,
              "старые тестовые решения убраны из рабочих счётчиков",
              str(summ["counters"]))
        check(int((summ["counters_test"] or {}).get("total") or 0) == 3,
              "и перенесены в тестовый счётчик (3)", str(summ["counters_test"]))
    finally:
        if saved_env is None:
            os.environ.pop("RAGRAF_GATE_TEST", None)
        else:
            os.environ["RAGRAF_GATE_TEST"] = saved_env
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
