# -*- coding: utf-8 -*-
"""Показать блоки mcp_server.py, на которые ссылается AGENTS.md."""

from __future__ import annotations

import re
from pathlib import Path

PATH = Path(r"C:\AutoClaw\RAGRAF\src\ragraf\mcp_server.py")
WATCH = re.compile(r"ragraf://|STATUS_URI|structuredContent|\"name\": \"ragraf-")


def main() -> int:
    lines = PATH.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, 1):
        if WATCH.search(line):
            print(f"{number}: {line.strip()[:120]}")
    print()
    for start in (1860, 1920, 2530, 2600, 2690):
        print(f"--- {start}")
        for number in range(start, start + 12):
            print(f"  {number}: {lines[number - 1].strip()[:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
