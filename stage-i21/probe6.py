# -*- coding: utf-8 -*-
"""Строки 10-14 каждого частичного перевода: где стоит примечание о неполноте."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
for name in ["README.de.md", "README.es.md", "README.hi.md", "README.zh.md"]:
    lines = (ROOT / "community" / name).read_text(encoding="utf-8").splitlines()
    print(f"===== {name}")
    for index in range(9, 15):
        if index < len(lines):
            print(f"  {index + 1}: {lines[index]}")
    print()
