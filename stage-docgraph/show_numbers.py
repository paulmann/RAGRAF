# -*- coding: utf-8 -*-
"""Где в документации стоят действующие числа операций и инструментов."""

from __future__ import annotations

import re
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
FILES = ["README.md", "AGENTS.md", "docs/AGENTS-context.md",
         "community/README.ru.md", "community/README.de.md",
         "community/README.hi.md", "community/README.zh.md",
         "community/README.es.md"]

PATTERN = re.compile(r"\b(62|69)\b")


def main() -> int:
    for relative in FILES:
        path = LIVE / relative
        if not path.exists():
            print(f"--- {relative}: файла нет")
            continue
        print(f"--- {relative}")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PATTERN.search(line):
                print(f"  {number}: {line.strip()[:150]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
