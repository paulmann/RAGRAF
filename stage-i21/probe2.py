# -*- coding: utf-8 -*-
"""Где встречается заполнитель «конфиг» и как устроена поставка (шаг разведки И21)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

PATTERNS = ("<конфиг>", "-конфиг-", "конфиг", "<config>", "<config.yml>")

for name in ["README.md", "community/README.ru.md", "community/README.de.md"]:
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    print(f"=== {name}")
    for token in PATTERNS:
        hits = [(index, line.strip()[:120]) for index, line in enumerate(lines, 1) if token in line]
        print(f"  {token!r}: {len(hits)}")
        for index, line in hits[:6]:
            print(f"     {index}: {line}")

print()
print("=== community/ состав")
for path in sorted((ROOT / "community").iterdir()):
    print("  " + path.name)

print()
print("=== tools/release/ состав")
for path in sorted((ROOT / "tools/release").iterdir()):
    print("  " + path.name)
