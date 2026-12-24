"""Проверка: типовые служебные каталоги агента вне первого индекса; excludes до сборки.

Дефект замера A/B MD.Viewer.Windows (23.12.2026): первый индекс включил
`.ghagent` (11 markdown; rev-0001 235 файлов → после excludes 224), а
`excludes add` ДО первого индекса отказывал («нужен существующий индекс»).

Проверяется:
  1. `.ghagent`, `_work`, `BASE`, `.tmp` есть и в `DEFAULT_EXCLUDES`
     (config.py), и в `EXCLUDE_DIRS` (init_corpus.py) — списки не расходятся;
  2. свежий клон с `.ghagent`, `_work`, `BASE`, `.tmp`: созданный конфиг
     несёт их в exclude, первый `index` не включает их пути в graph.sqlite;
  3. `excludes add` ДО первого индекса работает через CLI (без Facade) и
     пишет настройку; после индексации каталога в графе нет;
  4. доля путей с повторяющимся именем файла показывается до индексации.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-excl-agents-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import store  # noqa: E402
from ragraf.config import DEFAULT_EXCLUDES, load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import EXCLUDE_DIRS, create_config  # noqa: E402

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


def seed_project(root: Path) -> None:
    (root / "src").mkdir(parents=True)
    for i in range(4):
        (root / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                 encoding="utf-8", newline="\n")
    for name, text in {
        ".ghagent/wiki/Home.md": "# home\n",
        ".ghagent/wiki/Guide.md": "# guide\n",
        "_work/notes.md": "# notes\n",
        "BASE/before.md": "# before\n",
        ".tmp/draft.txt": "draft\n",
    }.items():
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    (root / "a" / "README.md").parent.mkdir(parents=True, exist_ok=True)
    (root / "a" / "README.md").write_text("# a\n", encoding="utf-8", newline="\n")
    (root / "b" / "README.md").parent.mkdir(parents=True, exist_ok=True)
    (root / "b" / "README.md").write_text("# b\n", encoding="utf-8", newline="\n")


def graph_paths(cfg) -> list[str]:
    conn = store.connect(cfg.graph_db, readonly=True)
    try:
        conn.row_factory = __import__("sqlite3").Row
        rev = conn.execute(
            "SELECT rev_id FROM rev ORDER BY rev_id DESC LIMIT 1").fetchone()["rev_id"]
        return [str(r["path"]) for r in conn.execute(
            "SELECT path FROM file WHERE rev_id = ?", (rev,)).fetchall()]
    finally:
        conn.close()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_excl_agents_"))
    old_cwd = os.getcwd()
    try:
        print("=" * 78)
        print("1. СПИСКИ: DEFAULT_EXCLUDES И EXCLUDE_DIRS СОГЛАСОВАНЫ")
        print("=" * 78)
        for name in (".ghagent", "_work", "BASE", ".tmp"):
            check(f"**/{name}/**" in DEFAULT_EXCLUDES,
                  f"{name} есть в DEFAULT_EXCLUDES")
            check(name in EXCLUDE_DIRS, f"{name} есть в EXCLUDE_DIRS")

        print("\n" + "=" * 78)
        print("2. СВЕЖИЙ КЛОН С .ghagent: ПЕРВЫЙ ИНДЕКС ЕГО НЕ ВКЛЮЧАЕТ")
        print("=" * 78)
        proj = tmp / "fresh"
        seed_project(proj)
        cfg_path, scan = create_config(proj, project="exclcheck",
                                       config_path=proj / "exclcheck.yaml")
        text = cfg_path.read_text(encoding="utf-8")
        cfg = load_config(cfg_path)
        check(any(".ghagent" in p for p in cfg.exclude),
              "созданный конфиг несёт .ghagent в exclude",
              str([p for p in cfg.exclude if "ghagent" in p]))
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=False, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "первый индекс выполнен", str(rep.notes))
        paths = graph_paths(cfg)
        noise = [p for p in paths if any(seg in p.split("/")
                                         for seg in (".ghagent", "_work", "BASE", ".tmp"))]
        check(not noise, "шумовых путей в graph.sqlite нет", str(noise[:6]))
        check(any(p.endswith("src/m0.php") for p in paths),
              "рабочие файлы проекта в индексе", str(paths[:6]))

        print("\n" + "=" * 78)
        print("3. EXCLUDES ДО ПЕРВОГО ИНДЕКСА (CLI БЕЗ ФАСАДА)")
        print("=" * 78)
        proj2 = tmp / "preindex"
        seed_project(proj2)
        (proj2 / "noise").mkdir()
        (proj2 / "noise" / "junk1.md").write_text("# j\n", encoding="utf-8", newline="\n")
        (proj2 / "noise" / "junk2.md").write_text("# j2\n", encoding="utf-8", newline="\n")
        (proj2 / "keepcode").mkdir()
        (proj2 / "keepcode" / "real.php").write_text("<?php function x() {}\n",
                                                     encoding="utf-8", newline="\n")
        cfg2_path, _ = create_config(proj2, project="precheck",
                                     config_path=proj2 / "precheck.yaml")
        text2 = cfg2_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false")
        cfg2_path.write_text(text2, encoding="utf-8", newline="\n")
        cfg2 = load_config(cfg2_path)
        check(not cfg2.graph_db.exists(), "индекса ещё нет — предпосылка верна")
        cli = [sys.executable, str(REPO / "tools" / "ragraf.py"), "-p", str(cfg2_path),
               "query", "excludes", "--action", "add", "--target", "noise"]
        proc = subprocess.run(cli, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=180, cwd=str(REPO))
        out = (proc.stdout or "") + (proc.stderr or "")
        check(proc.returncode == 0 and ("excludes" in out),
              "excludes add до индекса выполнен (CLI)", out[:200])
        cfg2 = load_config(cfg2_path)
        check("noise" in str(getattr(cfg2.index, "exclude_noisy_dirs", "")),
              "настройка записана в конфиг",
              str(getattr(cfg2.index, "exclude_noisy_dirs", "")))
        # Каталог с КОДОМ до индекса — отказ, конфиг не тронут.
        cli_bad = cli[:-1] + ["keepcode"]
        proc_bad = subprocess.run(cli_bad, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=180,
                                  cwd=str(REPO))
        cfg2b = load_config(cfg2_path)
        check("keepcode" not in str(getattr(cfg2b.index, "exclude_noisy_dirs", "")),
              "каталог с кодом не исключён без force",
              (proc_bad.stdout or "")[:200])
        idx2 = Indexer(cfg2)
        try:
            rep2 = idx2.run(with_vectors=False, budget_seconds=120)
        finally:
            idx2.close()
        check(rep2.ok, "индексация после excludes_preindex", str(rep2.notes))
        paths2 = graph_paths(cfg2)
        check(not any(p.startswith("noise/") for p in paths2),
              "noise не попал в graph.sqlite", str([p for p in paths2 if "noise" in p][:5]))
        check(any("keepcode/real.php" in p for p in paths2),
              "файл кода не потерян", str([p for p in paths2 if "keepcode" in p]))

        print("\n" + "=" * 78)
        print("4. ДОЛЯ ДУБЛЕЙ ИМЁН — ДО ИНДЕКСАЦИИ")
        print("=" * 78)
        from ragraf import ensure as ensure_mod  # noqa: PLC0415

        class Stub:
            notes: list[str] = []

        stub = Stub()
        stub.notes = []
        ensure_mod._note_repeated_names(cfg2, stub)
        text_notes = " ".join(stub.notes)
        check("путей с повторяющимся именем файла" in text_notes,
              "строка о доле путей с повторяющимся именем есть",
              text_notes[:160])
        check("README.md×2" in text_notes,
              "названы повторяющиеся имена", text_notes[:160])
    finally:
        os.chdir(old_cwd)
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
