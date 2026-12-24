"""Проверка: причина и инициатор отключения CPG записываются, а не теряются.

Дефект, который проверяется (замер A/B MD.Viewer.Windows, 23.12.2026):
rev-0005/rev-0006 получили capability=degraded и joern_used=0 при
joern_enabled=true в конфиге, а rev_history не назвала ни причины, ни того,
кто выключил CPG (быстрый режим сторожа, бюджет или конфиг).

Проверяется:
  1. чистая функция решения: бюджет, конфиг, быстрый режим, «собираем»;
  2. корпус с joern_enabled=false: rev.json и rev_history несут
     cpg.disabled_reason «config:…» и initiator «config», index_status их
     показывает, покрытие содержит cpg_disabled=1;
  3. быстрый прогон сторожа при joern_enabled=true: причина «fast_mode:…»,
     инициатор «watch»; Joern при этом не запускается;
  4. old-журнал без новых колонок мигрирует при открытии.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Каталог состояния — в песочнице: проверка не пишет в живой реестр и замки.
_STATE = Path(tempfile.mkdtemp(prefix="ragraf-cpg-reason-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import store  # noqa: E402
from ragraf import watch  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer, cpg_disabled_decision  # noqa: E402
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


def make_project(root: Path, *, joern: bool) -> Path:
    src = root / "src"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(4):
        (src / f"mod{i}.php").write_text(PHP % {"i": i}, encoding="utf-8",
                                         newline="\n")
    (root / ".gitignore").write_text("probe\n", encoding="utf-8", newline="\n")
    cfg_path, _ = create_config(root, project="cpgreason",
                                config_path=root / "cpgreason.yaml")
    text = cfg_path.read_text(encoding="utf-8")
    if not joern:
        text = text.replace("joern_enabled: true", "joern_enabled: false")
    text = text.replace("joern_server: true", "joern_server: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    return cfg_path


def rev_json(cfg) -> dict:
    return json.loads(Path(cfg.rev_file).read_text(encoding="utf-8"))


def history_row(cfg, rev: str) -> dict:
    ctrl = ControlStore(cfg)
    try:
        row = ctrl.conn.execute(
            "SELECT capability, joern_used, cpg_disabled_reason, cpg_initiator,"
            " cpg_downgrade_reason FROM rev_history WHERE rev_id = ?", (rev,)
        ).fetchone()
        return dict(row) if row else {}
    finally:
        ctrl.conn.close()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_cpg_reason_"))
    try:
        print("=" * 78)
        print("1. РЕШЕНИЕ: БЮДЖЕТ / КОНФИГ / БЫСТРЫЙ РЕЖИМ / СОБИРАЕМ")
        print("=" * 78)
        skip, reason, who = cpg_disabled_decision(joern_enabled=True, mode="full",
                                                  left=10.0)
        check(skip and reason.startswith("budget:") and who == "indexer",
              "бюджет < 45 с: причина budget, инициатор indexer",
              f"{skip} {reason!r} {who!r}")
        skip, reason, who = cpg_disabled_decision(joern_enabled=True, mode="full",
                                                  left=45.0)
        check(not skip and reason == "" and who == "",
              "ровно 45 с — порог не срабатывает", f"{skip} {reason!r}")
        skip, reason, who = cpg_disabled_decision(joern_enabled=False, mode="full",
                                                  left=None)
        check(skip and reason.startswith("config:") and who == "config",
              "выключено конфигом: config / config", f"{reason!r} {who!r}")
        skip, reason, who = cpg_disabled_decision(joern_enabled=False, mode="fast",
                                                  left=None)
        check(skip and reason.startswith("fast_mode:") and who == "watch",
              "быстрый режим: fast_mode / watch", f"{reason!r} {who!r}")
        skip, reason, who = cpg_disabled_decision(joern_enabled=True, mode="full",
                                                  left=100.0)
        check(not skip and reason == "" and who == "",
              "бюджет есть и ключ включён — CPG собирается", f"{skip} {reason!r}")

        print("\n" + "=" * 78)
        print("2. КОРПУС С joern_enabled=false: ПРИЧИНА В rev.json, ЖУРНАЛЕ, СТАТУСЕ")
        print("=" * 78)
        cfg_off_path = make_project(tmp / "off", joern=False)
        cfg_off = load_config(cfg_off_path)
        idx = Indexer(cfg_off)
        try:
            report = idx.run(with_vectors=False, budget_seconds=300)
        finally:
            idx.close()
        check(report.ok, "корпус с выключенным Joern проиндексирован",
              str(report.notes))
        rj = rev_json(cfg_off)
        cpg = rj.get("cpg") or {}
        check(str(cpg.get("disabled_reason") or "").startswith("config:"),
              "rev.json: cpg.disabled_reason начинается с config:",
              str(cpg.get("disabled_reason")))
        check(cpg.get("initiator") == "config",
              "rev.json: cpg.initiator == config", str(cpg.get("initiator")))
        row = history_row(cfg_off, rj.get("rev_id") or "")
        check(str(row.get("cpg_disabled_reason") or "").startswith("config:"),
              "rev_history: cpg_disabled_reason записан",
              str(row.get("cpg_disabled_reason")))
        check(row.get("cpg_initiator") == "config",
              "rev_history: cpg_initiator записан", str(row.get("cpg_initiator")))
        check(str(row.get("cpg_downgrade_reason") or "") == "",
              "первая ревизия: понижения относительно предыдущей нет",
              str(row.get("cpg_downgrade_reason"))[:120])
        # Вторая ревизия: у «предыдущей» помечаем cpg_used=1 (CPG была), затем
        # переиндексация с выключенным Joern — понижение обязано назвать причину.
        conn = store.connect(cfg_off.graph_db)
        conn.execute(
            "UPDATE coverage SET value = 1 WHERE rev_id = ? AND metric = 'cpg_used'",
            (rj.get("rev_id"),),
        )
        conn.commit()
        conn.close()
        idx = Indexer(cfg_off)
        try:
            report2 = idx.run(with_vectors=False, budget_seconds=300)
        finally:
            idx.close()
        check(report2.ok, "вторая ревизия проиндексирована", str(report2.notes))
        rj_off2 = rev_json(cfg_off)
        row_off2 = history_row(cfg_off, rj_off2.get("rev_id") or "")
        check((rj_off2.get("cpg") or {}).get("downgraded") is True,
              "rev.json: понижение покрытия отмечено",
              str((rj_off2.get("cpg") or {}).get("downgraded")))
        check("config" in str(row_off2.get("cpg_downgrade_reason") or "")
              and "ПОНИЖЕНИЕ" in str(row_off2.get("cpg_downgrade_reason") or ""),
              "rev_history: cpg_downgrade_reason называет причину",
              str(row_off2.get("cpg_downgrade_reason"))[:200])
        fc = Facade(cfg_off, tool="selftest", telemetry=False, watch=False)
        try:
            status = fc.op_index_status()
        finally:
            fc.close()
        res = status.get("result") or {}
        block = res.get("cpg") or {}
        check(str(block.get("disabled_reason") or "").startswith("config:"),
              "index_status.result.cpg.disabled_reason",
              str(block.get("disabled_reason")))
        check(block.get("initiator") == "config",
              "index_status.result.cpg.initiator", str(block.get("initiator")))
        cov = res.get("coverage") or {}
        check(float(cov.get("cpg_disabled") or 0) == 1.0,
              "покрытие: cpg_disabled=1", str(cov.get("cpg_disabled")))

        print("\n" + "=" * 78)
        print("3. БЫСТРЫЙ ПРОГОН СТОРОЖА ПРИ joern_enabled=true: fast_mode / watch")
        print("=" * 78)
        cfg_on_path = make_project(tmp / "on", joern=True)
        cfg_on = load_config(cfg_on_path)
        category = watch.category_for(cfg_on)
        ok, rev, secs, note = watch.run_reindex(
            cfg_on, category, trigger="test", mode="fast", budget_seconds=300)
        check(ok and bool(rev), "быстрый прогон выполнен", note)
        rj2 = rev_json(cfg_on)
        cpg2 = rj2.get("cpg") or {}
        check(str(cpg2.get("disabled_reason") or "").startswith("fast_mode:"),
              "rev.json: причина fast_mode", str(cpg2.get("disabled_reason")))
        check(cpg2.get("initiator") == "watch",
              "rev.json: инициатор watch", str(cpg2.get("initiator")))
        check(cpg2.get("mode") == "none",
              "rev.json: режим CPG none (собирать было нельзя)", str(cpg2.get("mode")))
        row2 = history_row(cfg_on, rj2.get("rev_id") or "")
        check(str(row2.get("cpg_disabled_reason") or "").startswith("fast_mode:"),
              "rev_history: fast_mode записан", str(row2.get("cpg_disabled_reason")))
        check(row2.get("cpg_initiator") == "watch",
              "rev_history: инициатор watch записан", str(row2.get("cpg_initiator")))
        fc2 = Facade(cfg_on, tool="selftest", telemetry=False, watch=False)
        try:
            res2 = (fc2.op_index_status().get("result") or {})
        finally:
            fc2.close()
        check(str((res2.get("cpg") or {}).get("disabled_reason") or "").startswith("fast_mode:"),
              "index_status показывает причину fast_mode",
              str((res2.get("cpg") or {}).get("disabled_reason")))
        # Временный корпус после удаления: никаких артефактов в живом корпусе.
        check(cfg_on.index.joern_enabled is True,
              "joern_enabled после быстрого прогона восстановлен")

        print("\n" + "=" * 78)
        print("4. МИГРАЦИЯ: СТАРЫЙ ЖУРНАЛ БЕЗ НОВЫХ КОЛОНОК")
        print("=" * 78)
        old_db = tmp / "old_control.sqlite"
        import sqlite3  # noqa: PLC0415

        conn = sqlite3.connect(str(old_db))
        conn.executescript("""
        CREATE TABLE rev_history (
          rev_id TEXT PRIMARY KEY, parent_rev TEXT, project TEXT NOT NULL,
          state TEXT NOT NULL, capability TEXT NOT NULL, created_at TEXT NOT NULL,
          sealed_at TEXT, heartbeat_at TEXT, corpus_hash TEXT NOT NULL,
          config_hash TEXT NOT NULL, files INTEGER, nodes INTEGER, edges INTEGER,
          joern_used INTEGER NOT NULL DEFAULT 0,
          schema_version INTEGER NOT NULL DEFAULT 2
        );
        """)
        conn.execute(
            "INSERT INTO rev_history(rev_id,project,state,capability,created_at,"
            "corpus_hash,config_hash,joern_used) VALUES('rev-0001','x','ready',"
            "'full','2026-12-01','h','c',1)"
        )
        conn.commit()
        conn.close()
        conn = sqlite3.connect(str(old_db))
        conn.row_factory = sqlite3.Row
        store.init_control(conn)
        cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(rev_history)")}
        check({"cpg_disabled_reason", "cpg_initiator", "cpg_downgrade_reason"} <= cols,
              "старый журнал получил три колонки причины CPG", str(sorted(cols)))
        conn.close()

        print("\n" + "=" * 78)
        print("5. C#: ЯЗЫК ВЫБРАН CSHARP, CPG ПОДТВЕРЖДАЕТ ВЫЗОВЫ (А НЕ 0 ИЗ 95)")
        print("=" * 78)
        from ragraf import cpg as cpg_mod  # noqa: PLC0415

        cs_dir = tmp / "cs"
        (cs_dir / "src").mkdir(parents=True)
        alpha = """using System;
namespace Demo.App;
public class Alpha {
    private readonly Beta beta = new();
    public int Run(int x) {
        return beta.Compute(x) + Helper.Twice(x);
    }
    public int Own() { return Run(2); }
}
public static class Helper {
    public static int Twice(int v) { return v * 2; }
}
"""
        beta = """namespace Demo.App;
public class Beta {
    public int Compute(int x) {
        int y = x + 1;
        return Aux.Square(y);
    }
}
public static class Aux {
    public static int Square(int v) { return v * v; }
}
"""
        gamma = """namespace Demo.App;
public class Gamma {
    public void Go() { var a = new Alpha(); a.Own(); }
}
"""
        for name, text in (("Alpha.cs", alpha), ("Beta.cs", beta), ("Gamma.cs", gamma)):
            (cs_dir / "src" / name).write_text(text, encoding="utf-8", newline="\n")
        cs_path, _ = create_config(cs_dir, project="cschild",
                                   config_path=cs_dir / "cschild.yaml")
        cs_cfg_text = cs_path.read_text(encoding="utf-8").replace(
            "joern_server: true", "joern_server: false")
        cs_path.write_text(cs_cfg_text, encoding="utf-8", newline="\n")
        cfg_cs = load_config(cs_path)
        scripts = cpg_mod.find_joern_scripts(cfg_cs)
        check("csharpsrc2cpg" in scripts, "csharpsrc2cpg найден в .tools/joern-cli",
              str(sorted(scripts)))
        runner = cpg_mod.JoernRunner(cfg_cs)
        check(runner.corpus_language() == "CSHARP",
              "язык корпуса C# выбран как CSHARP", str(runner.corpus_language()))
        if runner.status().available:
            idx_cs = Indexer(cfg_cs)
            try:
                rep_cs = idx_cs.run(with_vectors=False, budget_seconds=600)
            finally:
                idx_cs.close()
            check(rep_cs.ok, "C#-корпус проиндексирован с CPG", str(rep_cs.notes))
            rj_cs = rev_json(cfg_cs)
            cpg_cs = rj_cs.get("cpg") or {}
            check(cpg_cs.get("mode") == "built" and cpg_cs.get("used") is True,
                  "CPG для C# построена (mode=built)", str(cpg_cs))
            check(int(cpg_cs.get("calls_added") or 0) > 0,
                  "CPG подтвердила вызовы C# (calls_added > 0)",
                  str(cpg_cs.get("calls_added")))
            conn = store.connect(cfg_cs.graph_db, readonly=True)
            rows = conn.execute(
                "SELECT COUNT(*) AS c FROM edge WHERE rev_id = ? AND sources LIKE ?",
                (rj_cs.get("rev_id"), "%joern%"),
            ).fetchone()
            conn.close()
            check(int(rows["c"]) > 0, "в графе есть рёбра от Joern для C#",
                  str(rows["c"]))
        else:
            check(True, "Joern недоступен — сборка CPG C# пропущена (названо)")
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
