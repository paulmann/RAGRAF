#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Две правки чекера и сжатие абзаца AGENTS.md.

1. Образец числа проверок в шапке не видел формы «35 проверок»: `проверк[а-я]{0,2}`
   требует букву «к» сразу после «провер», а родительный падеж множественного числа
   её не имеет («провер-ок»). Измерено этапом И27: шапка говорила «35 проверок», и
   проверка объявила, что числа в шапке нет вовсе.
2. Бюджет инструкций агента: AGENTS.md обязан иметь запас не меньше 2 000 байт до
   заявленных 65 536. Добавленный абзац сокращён до исходной длины.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\AutoClaw\RAGRAF")

OLD_PATTERN = r"(\d+)\s+проверк[а-я]{0,2}"
NEW_PATTERN = r"(\d+)\s+провер(?:ок|к[а-я]{0,2})"

EDITS: list[tuple[str, str, str]] = [
    (
        "tools/Invoke-ProjectDoctrine.ps1",
        "            $stated = @([regex]::Matches($headerMatch.Groups[1].Value, '(\\d+)\\s+проверк[а-я]{0,2}'))",
        "            $stated = @([regex]::Matches($headerMatch.Groups[1].Value, '(\\d+)\\s+провер(?:ок|к[а-я]{0,2})'))",
    ),
    (
        "tools/Invoke-ProjectDoctrine.ps1",
        "    # Число проверок в шапке — против РЕЕСТРА, а не против литерала.\n",
        "    # Число проверок в шапке — против РЕЕСТРА, а не против литерала.\n"
        "    # Формы две: «34 проверки» и «35 проверок». Прежний образец требовал букву «к»\n"
        "    # сразу после «провер» и потому родительного падежа множественного числа не\n"
        "    # видел: шапка говорила «35 проверок», а проверка объявляла, что числа нет\n"
        "    # вовсе (измерено этапом И27 на переходе 34 → 35).\n",
    ),
    (
        "tests/test_quality_loop.py",
        'stated = re.findall(r"(\\d+)\\s+проверк[а-я]{0,2}", header.group(1)) if header else []',
        'stated = re.findall(r"(\\d+)\\s+провер(?:ок|к[а-я]{0,2})", header.group(1)) if header else []',
    ),
    (
        "AGENTS.md",
        "`checks: 35` (замер 27 октября 2026, добавлена проверка `Test-Glossary`: терминология\n"
        "переводов объявлена данными и подтверждается вхождениями; перед ней тем же днём —\n"
        "`Test-RagrafIgnored`: `.ragraf` не попадает в git; строка\n",
        "`checks: 35` (замер 27 октября 2026, добавлена проверка `Test-Glossary`:\n"
        "терминология переводов; строка\n",
    ),
]


def main() -> int:
    problems: list[str] = []
    for relative, old, new in EDITS:
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"нет {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        hits = text.count(old)
        if hits != 1:
            problems.append(f"{relative}: анкор встречается {hits} раз(а), а должен ровно один: {old[:60]!r}")
            continue
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        print(f"[ok] {relative}: правка применена")

    agents = ROOT / "AGENTS.md"
    if agents.is_file():
        size = agents.stat().st_size
        reserve = 65536 - size
        print(f"AGENTS.md: {size} байт, запас {reserve} байт (нужно не меньше 2000)")
        if reserve < 2000:
            problems.append(f"запас бюджета AGENTS.md {reserve} байт — меньше порога 2000")

    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        return 1
    print("правки применены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
