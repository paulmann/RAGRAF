#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Какая голова извлекается из шапки RELEASE-SOURCES.md и какие строки ей не отвечают."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
CLONE = r"C:\AutoClaw\RAGRAF-publish-i30\RAGRAF"
HEADER_COMMIT = re.compile(r"Публичный\s+`main`\s+на\s+момент\s+сверки:[^\n]{0,40}?([0-9a-f]{40})")
ROW = re.compile(r"^\| (?P<path>[^|]+?) \| (?P<url>https://github\.com/paulmann/RAGRAF/blob/(?P<commit>[0-9a-f]{40})/[^|]+) \|")


def check(label: str, text: str) -> None:
    match = HEADER_COMMIT.search(text)
    commit = match.group(1) if match else None
    print(f"{label}: голова из шапки = {commit}")
    bad = []
    good = 0
    for line in text.splitlines():
        row = ROW.match(line)
        if not row:
            continue
        if commit and commit not in row.group("url"):
            bad.append((row.group("path").strip(), row.group("commit")[:12]))
        else:
            good += 1
    print(f"  строк с адресом: {good + len(bad)}, не отвечают голове: {len(bad)}")
    for path, sha in bad[:30]:
        print(f"    {path} -> {sha}")


def main() -> int:
    check("живое дерево", LIVE.read_text(encoding="utf-8"))
    old = subprocess.run(["git", "-C", CLONE, "cat-file", "blob",
                          "c416bde:docs/03_implementation/RELEASE-SOURCES.md"],
                         capture_output=True, text=True, encoding="utf-8").stdout
    check("c416bde", old)
    return 0


if __name__ == "__main__":
    sys.exit(main())
