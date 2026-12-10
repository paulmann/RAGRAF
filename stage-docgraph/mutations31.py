# -*- coding: utf-8 -*-
"""Подсадки этапа 3.1: сломать по очереди механизм проверки чисел навыка.

Каждая подсадка — тот класс дефекта, который набор `tests/test_skill_numbers.py`
обязан ловить. Порядок: внести, прогнать набор, записать число провалов, вернуть
файл из резервной копии. Подсадка, которая не роняет набор, означает, что
утверждение в наборе не проверяется, — и это находка, а не успех.

Запуск: python mutations31.py [--only M2]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(tempfile.gettempdir()) / "ragraf-docgraph-backups" / "mutations31"
TEST = "tests/test_skill_numbers.py"

MUTATIONS: dict[str, dict] = {
    "M1": {
        "property": "правила источника навыка применяются (иначе числа не сверяются вовсе)",
        "files": {
            "tools/check_skill_variants.py": [(
                '    source_rules = declaration.get("source_rules") or {}\n',
                '    source_rules = {}\n',
            )],
        },
    },
    "M2": {
        "property": "шаблон числа видит форму «проверок»",
        "files": {
            "tools/check_skill_variants.py": [(
                'NUMBER_CLAIM = re.compile(r"(\\d+)\\s*(операци|инструмент|провер)")',
                'NUMBER_CLAIM = re.compile(r"(\\d+)\\s*(операци|инструмент|проверк)")',
            )],
        },
    },
    "M3": {
        "property": "у SKILL.md считаются только выделенные числа, а история — нет",
        "files": {
            "tools/check_skill_variants.py": [(
                '        spans = re.findall(r"\\*\\*(.+?)\\*\\*", text, re.S)\n'
                '        claims = [match for span in spans for match in NUMBER_CLAIM.finditer(span)]\n',
                '        spans = [text]\n'
                '        claims = [match for span in spans for match in NUMBER_CLAIM.finditer(span)]\n',
            )],
        },
    },
    "M4": {
        "property": "--root переключает проверку на другое дерево",
        "files": {
            # Подсадка правится ЗДЕСЬ в живом файле, но набор запускает КОПИЮ
            # инструмента из песочницы, поэтому эффект нулевой — и это измерено.
            # Поведение флага проверяется в самом наборе (раздел 0.5): инструмент
            # из одной песочницы запускается на другой и обязан найти порчу там.
            "tools/check_skill_variants.py": [(
                "    global REPO, DECLARATION, MCP_SERVER, FACADE, DOCTRINE\n",
                "    global REPO, DECLARATION, MCP_SERVER, FACADE, DOCTRINE\n"
                "    return\n",
            )],
        },
    },
}


def run_test() -> tuple[int, list[str], str]:
    result = subprocess.run([sys.executable, TEST], cwd=str(REPO),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=1200)
    text = (result.stdout or "") + (result.stderr or "")
    fails = [line.strip() for line in text.splitlines() if "[FAIL]" in line]
    match = re.search(r"провалено:?\s*(\d+)", text)
    return (int(match.group(1)) if match else -1), fails, text


def main() -> int:
    only = ""
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    print("=" * 78)
    print("ЭТАЛОН: набор на неизменённом коде")
    print("=" * 78)
    baseline, fails, text = run_test()
    print(f"  провалов: {baseline}")
    if baseline != 0:
        print("  эталон не зелёный — разбор нужен до подсадок:")
        for line in (fails or text.strip().splitlines()[-5:]):
            print(f"    {line}")
        return 1

    BACKUP.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, int]] = []
    for name, spec in MUTATIONS.items():
        if only and name != only:
            continue
        kept: list[tuple[Path, Path]] = []
        try:
            for relative, edits in spec["files"].items():
                path = REPO / relative
                keep = BACKUP / f"{name}-{path.name}"
                shutil.copy2(path, keep)
                kept.append((path, keep))
                content = path.read_text(encoding="utf-8")
                for old, new in edits:
                    if content.count(old) != 1:
                        raise SystemExit(f"{name}: {relative}: вхождений "
                                         f"{content.count(old)} (нужно одно)")
                    content = content.replace(old, new, 1)
                path.write_text(content, encoding="utf-8", newline="\n")
            print()
            print("=" * 78)
            print(f"{name}: {spec['property']}")
            print("=" * 78)
            failed, fails, _ = run_test()
            print(f"  провалов: {failed}")
            for line in fails:
                print(f"    {line}")
            rows.append((name, spec["property"], failed))
        finally:
            for path, keep in kept:
                shutil.copy2(keep, path)
            print(f"  код возвращён (копии — {BACKUP})")

    print()
    print("=" * 78)
    print("СВОДКА ПОДСАДОК ЭТАПА 3.1")
    print("=" * 78)
    for name, prop, failed in rows:
        verdict = "ловится" if failed > 0 else "НЕ ЛОВИТСЯ"
        print(f"  {name}: провалов {failed} — {verdict}; {prop}")
    return 0 if all(failed > 0 for _n, _p, failed in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
