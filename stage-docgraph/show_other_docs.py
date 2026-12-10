# -*- coding: utf-8 -*-
"""Прочие документы, где заявлено число операций или инструментов."""

from __future__ import annotations

import re
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
FILES = ["docs/03_implementation/INTEGRATION.md",
         "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
         "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
         "docs/03_implementation/HARNESS_INTEGRATION.md",
         "docs/05_article/RAGRAF_ARTICLE.md"]
PATTERN = re.compile(r"\b(62|64|69|71)\b")


def main() -> int:
    for relative in FILES:
        path = LIVE / relative
        if not path.exists():
            print(f"--- {relative}: файла нет")
            continue
        print(f"--- {relative}")
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if PATTERN.search(line):
                print(f"  {number}: {line.strip()[:170]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
