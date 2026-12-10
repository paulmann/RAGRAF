# -*- coding: utf-8 -*-
"""Дополнить песочницу источником обложки (editions/ в поставку не входит)."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
dest = Path(sys.argv[1])
source = LIVE / "editions/legacy-v0.1.0/assets/social-preview.png"
target = dest / "editions/legacy-v0.1.0/assets/social-preview.png"
target.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(source, target)
print(f"источник обложки в песочнице: {target} ({target.stat().st_size} б)")
