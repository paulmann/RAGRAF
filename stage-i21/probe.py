# -*- coding: utf-8 -*-
"""Замер исходного состояния переводов README (этап И21, шаг разведки).

Ничего не меняет: печатает факты, на которых будет стоять проверка
tools/check_translations.py.

Запуск: python stage-i21/probe.py [--root C:\\AutoClaw\\RAGRAF]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

TRANSLATIONS = [
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]

LINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\n]+)\)")
CYRILLIC = re.compile(r"[\u0400-\u04FF]")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = ap.parse_args()
    root = Path(args.root)

    main_text = (root / "README.md").read_text(encoding="utf-8")
    main_lines = main_text.split("\n")
    print(f"README.md: строк {len(main_lines)}, H2 {sum(1 for l in main_lines if l.startswith('## '))}")

    for name in TRANSLATIONS:
        path = root / name
        if not path.is_file():
            print(f"=== {name}: ФАЙЛА НЕТ")
            continue
        text = path.read_text(encoding="utf-8")
        lines = text.split("\n")
        h2 = sum(1 for line in lines if line.startswith("## "))
        cyr = [index for index, line in enumerate(lines, 1) if CYRILLIC.search(line)]
        links = []
        for index, line in enumerate(lines, 1):
            for target in LINK.findall(line):
                target = target.strip()
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                links.append((index, target))
        missing = []
        for index, target in links:
            clean = target.split("#", 1)[0].strip()
            if not clean:
                continue
            if not (root / clean).exists():
                missing.append((index, target))
        print(f"=== {name}: строк {len(lines)}, H2 {h2}, ссылок {len(links)}, битых {len(missing)}")
        print(f"    кириллица в строках: {cyr[:6]}{' …' if len(cyr) > 6 else ''} (всего {len(cyr)})")
        for index, target in missing:
            print(f"    битая {index}: {target}")
        for flag in ("docs/ru/", "docs/DEFECTS.md", "<конфиг>"):
            if flag in text:
                print(f"    запрещённое: {flag!r} встречается {text.count(flag)} раз")
        # первые пять строк после заголовка — шапка
        print("    шапка:")
        for index, line in enumerate(lines[1:7], 2):
            print(f"      {index}: {line[:160]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
