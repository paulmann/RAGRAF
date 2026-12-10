# -*- coding: utf-8 -*-
"""Где в дереве объявлены ссылки «файл:строка» на чекер и число проверок."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SKIP_PARTS = {".git", ".ragraf", ".venv", ".tools", ".staging", "node_modules", ".zwork",
              "archive", "workspace", ".ort_gpu_probe", ".pytest_cache", "harness",
              "editions/legacy-v0.1.0"}

TARGETS = ("Invoke-ProjectDoctrine", "check_bom_crlf", "check_community_wrapper",
           "check_single_delivery")

hits = 0
for path in sorted(ROOT.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in {".md", ".py", ".ps1", ".yml", ".toml", ".json", ".txt"}:
        continue
    rel = path.relative_to(ROOT).as_posix()
    if set(rel.split("/")) & SKIP_PARTS:
        continue
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    for index, line in enumerate(text.splitlines(), 1):
        if not any(name in line for name in TARGETS):
            continue
        if re.search(r"(Invoke-ProjectDoctrine\.ps1|check_bom_crlf\.py|check_community_wrapper\.py|check_single_delivery\.py)[:`'\"\s]*\d+", line) or re.search(r"\b(строка|строк[аеи]|line)\s+\d+", line):
            print(f"{rel}:{index}: {line.strip()[:190]}")
            hits += 1
print(f"всего строк со ссылкой на номер: {hits}")
