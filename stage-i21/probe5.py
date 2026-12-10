# -*- coding: utf-8 -*-
"""Полный текст шапки каждого частичного перевода (для выбора признаков)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
for name in ["README.de.md", "README.es.md", "README.hi.md", "README.zh.md"]:
    lines = (ROOT / "community" / name).read_text(encoding="utf-8").splitlines()
    print(f"===== {name} (строк {len(lines)})")
    for index, line in enumerate(lines[1:9], 2):
        print(f"  {index}: {line}")
    print()
