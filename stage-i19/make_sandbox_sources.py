# -*- coding: utf-8 -*-
"""Песочница для sources_table.py: копия обвязки, документа и приманки."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = Path(sys.argv[1])

if SANDBOX.exists():
    shutil.rmtree(SANDBOX)
(SANDBOX / "docs/03_implementation").mkdir(parents=True)

shutil.copytree(LIVE / "community", SANDBOX / "community")
shutil.copy2(LIVE / "docs/03_implementation/RELEASE-SOURCES.md",
             SANDBOX / "docs/03_implementation/RELEASE-SOURCES.md")

# приманки: копии того же документа и обвязки рядом, но не в community/
(SANDBOX / "docs/03_implementation").mkdir(exist_ok=True)
shutil.copy2(LIVE / "docs/03_implementation/RELEASE-SOURCES.md",
             SANDBOX / "docs/03_implementation/RELEASE-SOURCES.md.bak")
backup = SANDBOX / "community_backup"
backup.mkdir()
shutil.copy2(LIVE / "community/CHANGELOG.md", backup / "CHANGELOG.md")
(SANDBOX / "src/ragraf").mkdir(parents=True)
shutil.copy2(LIVE / "src/ragraf/__init__.py", SANDBOX / "src/ragraf/__init__.py")

print(f"песочница собрана: {SANDBOX}")
print("  community файлов:", sum(1 for p in (SANDBOX / 'community').rglob('*') if p.is_file()))
