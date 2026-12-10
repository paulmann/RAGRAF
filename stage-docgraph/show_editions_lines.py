# -*- coding: utf-8 -*-
"""Где в документах изданий заявлены числа Pro-возможностей и строки таблиц."""

from __future__ import annotations

import re
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
FILES = ["docs/03_implementation/EDITIONS-PRO.md", "enterprise/PRO-TIER.md"]


def main() -> int:
    for relative in FILES:
        print(f"--- {relative}")
        for number, line in enumerate(
                (LIVE / relative).read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"возможност|^\| `", line):
                print(f"  {number}: {line.strip()[:150]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
