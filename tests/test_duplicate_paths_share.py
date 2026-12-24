"""Проверка: доля путей-копий, источник (artifacts/) и разбивка по каталогам.

Дефект замера A/B MD.Viewer.Windows: ensure предупредил «126 из 235 путей
(53,6 %) с повторяющимся именем»; проверка graph.sqlite rev-0006 показала
101 файл из `artifacts/` (старые пакеты, .gitignore проекта, но не exclude
корпуса), 109 путей в группах повторов, wiki/ 55, .ghagent исключён.

Проверяется:
  1. `artifacts/` — в DEFAULT_EXCLUDES и init_corpus.EXCLUDE_DIRS;
  2. свежий проект с artifacts/package/…/docs/ARCHITECTURE.md + docs/ +
     wiki/: artifacts не попадает в скан, повторяющиеся имена считаются по
     оставшимся (docs/ и wiki/), by_dir называет источники;
  3. ensure._note_repeated_names печатает «источники: …» и подсказку про
     artifacts/;
  4. на корпусе без artifacts (как MD.Viewer 1.7.0) предупреждения нет,
     если повторяющихся имён <= 10 %.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-dup-paths-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import corpus  # noqa: E402
from ragraf.config import DEFAULT_EXCLUDES, load as load_config  # noqa: E402
from ragraf.ensure import _note_repeated_names  # noqa: E402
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


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_dup_paths_"))
    try:
        print("=" * 78)
        print("1. ПРАВИЛО: artifacts/ В БАЗОВЫХ ИСКЛЮЧЕНИЯХ И В INIT")
        print("=" * 78)
        check("**/artifacts/**" in DEFAULT_EXCLUDES,
              "**/artifacts/** в DEFAULT_EXCLUDES")
        check("artifacts" in EXCLUDE_DIRS, "artifacts в init EXCLUDE_DIRS")

        print("\n" + "=" * 78)
        print("2. ПРИМАНКА: artifacts/ НЕ В СКАНЕ, ПОВТОРЫ СЧИТАЮТСЯ ПО ОСТАТКУ")
        print("=" * 78)
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(4):
            (proj / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        for rel, body in {
            "docs/ARCHITECTURE.md": "# architecture docs\n",
            "wiki/ARCHITECTURE.md": "# architecture wiki copy\n",
            "artifacts/package/MD.Viewer-1.0.0/docs/ARCHITECTURE.md": "# old pkg\n",
            "artifacts/package/MD.Viewer-1.0.0/docs/README.md": "# old readme\n",
        }.items():
            p = proj / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8", newline="\n")
        cfg_path, _ = create_config(proj, project="dupcheck",
                                    config_path=proj / "dupcheck.yaml")
        cfg = load_config(cfg_path)
        scan = corpus.scan(cfg, digest=False)
        paths = [f.path for f in scan.files]
        check(not any(p.startswith("artifacts/") for p in paths),
              "artifacts/ не попал в скан", str([p for p in paths if "artifacts" in p]))
        share = scan.repeated_name_share()
        check(share["repeated"] == 2 and share["files"] == 6,
              "повторяющиеся: 2 из 6 (ARCHITECTURE.md в docs/ и wiki/)",
              str(share))
        dirs = {d["dir"]: d["files"] for d in share.get("by_dir") or []}
        check(dirs == {"docs/": 1, "wiki/": 1},
              "by_dir называет источники docs/ и wiki/", str(dirs))
        check(share.get("top") and share["top"][0]["name"] == "ARCHITECTURE.md",
              "top называет имя", str(share.get("top")))

        print("\n" + "=" * 78)
        print("3. ЗАМЕТКА ENSURE: ИСТОЧНИКИ И ПОДСКАЗКА ПРО artifacts/")
        print("=" * 78)

        class Stub:
            notes: list[str] = []

        stub = Stub()
        stub.notes = []
        _note_repeated_names(cfg, stub)
        text = " ".join(stub.notes)
        check("путей с повторяющимся именем файла: 2 из 6 (33.3 %)" in text,
              "доля названа", text[:200])
        check("источники: docs/×1, wiki/×1" in text,
              "источники названы в строке", text[:200])
        check("artifacts/" in text,
              "подсказка называет artifacts/ (базовое исключение)", text[:400])

        print("\n" + "=" * 78)
        print("4. КОРПУС БЕЗ artifacts (КАК MD.Viewer 1.7.0): ПРЕДУПРЕЖДЕНИЯ НЕТ")
        print("=" * 78)
        proj2 = tmp / "clean"
        (proj2 / "src").mkdir(parents=True)
        for i in range(4):
            (proj2 / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        (proj2 / "docs").mkdir()
        (proj2 / "docs" / "guide.md").write_text("# guide\n", encoding="utf-8",
                                                 newline="\n")
        cfg2_path, _ = create_config(proj2, project="cleandup",
                                     config_path=proj2 / "cleandup.yaml")
        cfg2 = load_config(cfg2_path)
        scan2 = corpus.scan(cfg2, digest=False)
        share2 = scan2.repeated_name_share()
        check(share2["repeated"] == 0 and share2["share"] == 0.0,
              "повторов имён нет (0 из 5)", str(share2))
        stub2 = Stub()
        stub2.notes = []
        _note_repeated_names(cfg2, stub2)
        check(not any("ВНИМАНИЕ: больше 10 %" in n for n in stub2.notes),
              "предупреждения «больше 10 %» нет", str(stub2.notes))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if PASS and FAIL == 0 else (0 if FAIL == 0 else 1)


if __name__ == "__main__":
    raise SystemExit(main())
