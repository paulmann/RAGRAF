"""Кто меняет живое дерево: сверка подозрительных файлов с опубликованным main."""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
CLONE = Path(os.environ.get("TEMP", ".")) / "ragraf-pub-i24d"   # клон на коммите d0acccb

FILES = [
    "AGENTS.md",
    "tools/Invoke-ProjectDoctrine.ps1",
    "tools/check_ragraf_ignored.py",
    "harness/agents-section.md",
    "harness/skills/ragraf-core/SKILL.md",
    "docs/skills/ragraf-core/SKILL.md",
    ".interpreter",
    "tests/test_quality_loop.py",
    "docs/03_implementation/RELEASE-SOURCES.md",
    "community/README.es.md",
]


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "нет файла"


for name in FILES:
    left = LIVE / name
    right = CLONE / name
    same = digest(left) == digest(right)
    print(f"{'равен опубликованному' if same else 'ОТЛИЧАЕТСЯ от main':<24} {name:<45} "
          f"дерево {digest(left)[:12]} ({left.stat().st_size if left.is_file() else 0} б)  "
          f"main {digest(right)[:12]} ({right.stat().st_size if right.is_file() else 0} б)")

print()
print("HEAD клона сверки:", subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(CLONE),
                                            capture_output=True, text=True).stdout.strip())
