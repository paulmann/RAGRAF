# -*- coding: utf-8 -*-
"""Показать точные фрагменты строк с числами поверхности во всех README."""

from __future__ import annotations

import re
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
FILES = ["community/README.ru.md", "community/README.de.md",
         "community/README.hi.md", "community/README.zh.md",
         "community/README.es.md"]
WANT = ("62", "69")


def main() -> int:
    for relative in FILES:
        print(f"=== {relative}")
        for number, line in enumerate(
                (LIVE / relative).read_text(encoding="utf-8").splitlines(), 1):
            for token in WANT:
                for match in re.finditer(rf"\b{token}\b", line):
                    start = max(0, match.start() - 40)
                    end = min(len(line), match.end() + 40)
                    print(f"  {number}: …{line[start:end]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
