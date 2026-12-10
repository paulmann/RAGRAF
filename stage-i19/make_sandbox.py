# -*- coding: utf-8 -*-
"""Песочница для bump_040.py: боевые имена, структура и приманки.

Приманки (не должны измениться ни на байт):
  * `src/ragraf/__init__.py.bak` — свежая копия того же файла;
  * `community/CHANGELOG.ru.md` — похожее имя, другое содержимое;
  * `enterprise/README.md.old` — прежняя версия README;
  * `community/ROADMAP.md.bak`.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = Path(sys.argv[1])

FILES = [
    "src/ragraf/__init__.py",
    "community/CITATION.cff",
    "community/CHANGELOG.md",
    "community/ROADMAP.md",
    "enterprise/README.md",
]

if SANDBOX.exists():
    shutil.rmtree(SANDBOX)

for name in FILES:
    target = SANDBOX / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LIVE / name, target)

# приманки
(SANDBOX / "src/ragraf/__init__.py.bak").write_bytes((LIVE / "src/ragraf/__init__.py").read_bytes())
(SANDBOX / "community/CHANGELOG.ru.md").write_bytes(
    "# История изменений\n\n## [0.3.1] — 2026-10-26\n\nНичего не менялось.\n".encode("utf-8")
)
(SANDBOX / "enterprise/README.md.old").write_bytes((LIVE / "enterprise/README.md").read_bytes())
(SANDBOX / "community/ROADMAP.md.bak").write_bytes((LIVE / "community/ROADMAP.md").read_bytes())

print(f"песочница собрана: {SANDBOX}")
for path in sorted(SANDBOX.rglob("*")):
    if path.is_file():
        print(f"  {path.relative_to(SANDBOX)}  {path.stat().st_size} б")
