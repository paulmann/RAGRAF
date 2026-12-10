# -*- coding: utf-8 -*-
"""Размеры каталогов живого дерева: сколько стоит копия для песочницы."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
NAMES = ["src", "tools", "tests", "admin", "bench", "docs", "scripts", "examples",
         "community", "enterprise", "editions", "catalog", "config", "workspace",
         "harness", "archive", ".staging", ".venv", ".tools", "node_modules", ".ragraf"]

total = 0
for name in NAMES:
    path = ROOT / name
    if not path.is_dir():
        print(f"{name}: нет")
        continue
    size = 0
    count = 0
    for item in path.rglob("*"):
        if item.is_file():
            count += 1
            try:
                size += item.stat().st_size
            except OSError:
                pass
    total += size
    print(f"{name}: файлов {count}, {size / 1048576:.1f} МБ")

print(f"ИТОГО перечисленного: {total / 1048576:.1f} МБ")
