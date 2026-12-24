# -*- coding: utf-8 -*-
"""Grep-инвариант: навык, справка и семантика телеметрии — по фактическому CLI.

Идея `skill-help-telemetry-sync` (замер A/B MD.Viewer.Windows, 23.12.2026).
Навык обещал `ensure <каталог>`, который падал с ConfigError; `freshness`
описывался как переиндексирующий; `repo_map.detail` не знал `compact`;
`replacing_chars` читался как измерение, а `est_lines_not_read` — как факт;
`usage --agent` не был назван примером. Чекер обязан падать, если пример или
имя поля в навыке/справке разошлись с кодом.

Проверки:
  1. `ensure <каталог проекта>` из навыка проходит без ConfigError (живой
     прогон на временном проекте с изолированным реестром);
  2. `freshness` в навыке — только чтение, пересборка явным `--reindex`;
     справка CLI знает `--reindex`;
  3. `repo_map.detail` в навыке перечисляет `compact`, и код его принимает;
  4. `replacing_output_chars` / `replaces_candidates_chars` и пометка ОЦЕНКИ
     для `est_lines_not_read` есть в навыке и в коде телеметрии;
  5. `RAGRAF_MEASURE` назван в навыке и жив в measure.py;
  6. `usage --agent AutoClaw` и алиас `--agent-name` есть в справке CLI;
  7. старые формулировки («при необходимости реиндексация», `repo_map.detail`
     без compact) в навыке не встречаются.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = REPO / "docs" / "skills" / "ragraf-core" / "SKILL.md"
OPS = REPO / "docs" / "skills" / "ragraf-core" / "reference" / "operations.md"
REPAIR = REPO / "docs" / "skills" / "ragraf-core" / "reference" / "repair.md"

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f"\n      {detail}" if detail else ""))


def run(*args: str, env: dict | None = None, timeout: int = 240):
    e = {**os.environ}
    for k in ("RAGRAF_MEASURE", "RAGRAF_PHASE", "RAGRAF_QUERY_ID", "RAGRAF_GATE_TEST"):
        e.pop(k, None)
    if env:
        e.update(env)
    return subprocess.run(
        [sys.executable, str(REPO / "tools" / "ragraf.py"), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, cwd=str(REPO), env=e)


def main() -> int:
    skill = SKILL.read_text(encoding="utf-8")
    ops = OPS.read_text(encoding="utf-8")
    repair = REPAIR.read_text(encoding="utf-8")
    code_cli = (REPO / "src" / "ragraf" / "cli.py").read_text(encoding="utf-8")
    code_tel = (REPO / "src" / "ragraf" / "telemetry.py").read_text(encoding="utf-8")
    code_measure = (REPO / "src" / "ragraf" / "measure.py").read_text(encoding="utf-8")
    code_facade = (REPO / "src" / "ragraf" / "facade.py").read_text(encoding="utf-8")

    print("=" * 78)
    print("1. ENSURE <КАТАЛОГ ПРОЕКТА> — БЕЗ ConfigError")
    print("=" * 78)
    tmp = Path(tempfile.mkdtemp(prefix="ragraf-skill-sync-"))
    try:
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        (proj / ".git").mkdir()
        for i in range(4):
            (proj / "src" / f"f{i}.php").write_text(
                f"<?php\nfunction f{i}($x) {{ return $x; }}\n",
                encoding="utf-8", newline="\n")
        env = {"RAGRAF_CATALOG_DIR": str(tmp / "cat"),
               "RAGRAF_CONFIG_DIR": str(tmp / "cat" / "config")}
        p = run("ensure", str(proj), "--no-index", "--json", env=env)
        out = (p.stdout or "") + (p.stderr or "")
        check("ConfigError" not in out, "ensure <каталог> не падает ConfigError",
              out[-400:])
        check('"status": "created"' in out or '"status": "actual"' in out,
              "ensure <каталог> создаёт корпус (status created/actual)", out[:400])
        check("ensure <каталог проекта>" in skill,
              "навык называет пример ensure <каталог проекта>")
        eh = run("ensure", "--help", env=env)
        ehelp = (eh.stdout or "") + (eh.stderr or "")
        check("root" in ehelp and "[root]" in ehelp,
              "справка ensure знает позиционный каталог [root]", ehelp[:300])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n" + "=" * 78)
    print("2. FRESHNESS — ТОЛЬКО ЧТЕНИЕ; ПЕРЕСБОРКА ЯВНЫМ --reindex")
    print("=" * 78)
    check("freshness --reindex" in skill or "freshness --reindex" in ops,
          "навык называет явный freshness --reindex")
    check("только читает" in skill or "только чтение" in ops,
          "навык говорит, что freshness по умолчанию только читает")
    check("при необходимости реиндексация" not in ops,
          "старая формулировка «при необходимости реиндексация» убрана из operations.md")
    fh = run("query", "freshness", "--help")
    fhelp = (fh.stdout or "") + (fh.stderr or "")
    check("--reindex" in fhelp, "справка query freshness знает --reindex", fhelp[-400:])
    pos = code_cli.find('pq.add_argument("--reindex"')
    snippet = code_cli[pos:pos + 400] if pos >= 0 else ""
    check(pos >= 0 and "freshness" in snippet,
          "CLI-парсер query объявляет --reindex с описанием freshness",
          snippet[:200])
    fm = re.search(r"def op_freshness\(self[^\n]*\n", code_facade)
    check(bool(fm) and "reindex" in fm.group(0),
          "op_freshness принимает reindex (по умолчанию false)", str(fm.group(0)) if fm else "")

    print("\n" + "=" * 78)
    print("3. REPO_MAP.DETAIL — COMPACT")
    print("=" * 78)
    check("(`normal`, `deep`, `compact`)" in ops or "`, `compact`" in ops,
          "operations.md перечисляет repo_map.detail с compact")
    check('("repo_map", "detail")' in code_facade or '"detail"' in code_facade,
          "facade объявляет detail для repo_map")
    check("compact" in code_facade and '"compact"' in code_facade,
          "код facade знает значение compact")

    print("\n" + "=" * 78)
    print("4. REPLACING-СЕМАНТИКА И ОЦЕНКА СТРОК")
    print("=" * 78)
    check("replacing_output_chars" in ops and "replaces_candidates_chars" in ops,
          "operations.md различает replacing_output_chars и replaces_candidates_chars")
    check("НЕ факт экономии" in ops or "НЕ факт" in skill,
          "навык помечает replaces_candidates_chars как НЕ факт экономии")
    check("ОЦЕНКА" in skill or "ОЦЕНКА" in ops,
          "навык помечает оценку строк как ОЦЕНКУ")
    check("replacing_output_chars" in code_tel and "replaces_candidates_chars" in code_tel,
          "telemetry.summary отдаёт оба имени")
    check('est_lines_not_read_label' in code_tel and '"оценка"' in code_tel,
          "telemetry помечает est_lines_not_read как оценку")

    print("\n" + "=" * 78)
    print("5. RAGRAF_MEASURE В A/B")
    print("=" * 78)
    check("RAGRAF_MEASURE" in skill, "навык называет RAGRAF_MEASURE")
    check("RAGRAF_MEASURE" in code_measure, "measure.py читает RAGRAF_MEASURE")
    check("measure.py" in skill or "measure" in skill,
          "навык ссылается на measure.py")

    print("\n" + "=" * 78)
    print("6. USAGE --AGENT: ПРИМЕР И АЛИАС В СПРАВКЕ")
    print("=" * 78)
    uh = run("usage", "--help")
    uhelp = " ".join(((uh.stdout or "") + (uh.stderr or "")).split())
    check("usage --agent AutoClaw" in uhelp,
          "справка usage называет пример --agent AutoClaw", uhelp[:400])
    check("--agent-name" in uhelp, "справка usage называет алиас --agent-name")
    check("usage --agent" in skill or "usage --agent" in ops,
          "навык называет usage --agent (алиас --agent-name)")

    print("\n" + "=" * 78)
    print("7. РЕМОНТ: СТАРЫЕ ФОРМУЛИРОВКИ НЕ ЖИВУТ")
    print("=" * 78)
    check("(`normal`, `deep`)" not in ops,
          "operations.md не перечисляет detail без compact")
    check(repair.strip() != "", "reference/repair.md на месте и не пуст")

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
