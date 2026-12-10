# -*- coding: utf-8 -*-
"""Кто в дереве ссылается на assets/ и какие картинки вообще есть."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SKIP = {".git", ".ragraf", ".venv", ".tools", ".staging", "node_modules", ".zwork",
        "archive", "workspace", ".ort_gpu_probe", ".pytest_cache", "harness"}

IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\n]+)\)")

print("=== ссылки на изображения в документах поставки")
for base in ["README.md", "community", "docs", "editions", "enterprise", "admin"]:
    path = ROOT / base
    files = [path] if path.is_file() else [
        p for p in path.rglob("*.md") if not (set(p.relative_to(ROOT).parts) & SKIP)
    ]
    for file in files:
        text = file.read_text(encoding="utf-8", errors="replace")
        for index, line in enumerate(text.splitlines(), 1):
            for target in IMAGE.findall(line):
                target = target.strip()
                if target.startswith(("http://", "https://")):
                    continue
                exists = (ROOT / target.split("#")[0]).exists()
                print(f"  {file.relative_to(ROOT).as_posix()}:{index} → {target} {'ЕСТЬ' if exists else 'НЕТ'}")
