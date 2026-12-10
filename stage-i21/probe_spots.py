# -*- coding: utf-8 -*-
"""Точный текст мест, где названо число проверок и номер строки чекера."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SPOTS = {
    "AGENTS.md": (663, 674),
    "docs/AGENTS-context.md": (612, 620),
    "docs/AGENTS-context.md#2": (812, 822),
    "docs/03_implementation/HARNESS_INTEGRATION.md": (106, 114),
    "docs/03_implementation/EDITIONS-PRO.md": (124, 132),
    "docs/skills/ragraf-core/reference/repair.md": (196, 206),
}

for key, (start, end) in SPOTS.items():
    name = key.split("#")[0]
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    print(f"===== {name}:{start}-{end}")
    for index in range(start - 1, min(end, len(lines))):
        print(f"  {index + 1}: {lines[index]}")
    print()

harness = ROOT / "harness/skills/ragraf-core/reference/repair.md"
if harness.is_file():
    text = harness.read_text(encoding="utf-8")
    print("harness repair.md содержит '32 проверк':", "32 проверк" in text)
(ROOT / "docs/02_architecture/ACCEPTANCE.md")
