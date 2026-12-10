# -*- coding: utf-8 -*-
"""Точный вид строк вокруг реестра проверок."""
from __future__ import annotations

import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
text = (root / "tools/Invoke-ProjectDoctrine.ps1").read_text(encoding="utf-8")
index = text.find("$script:CheckFunctions = @(")
print("позиция реестра:", index)
print("контекст (repr):", repr(text[index - 30:index + 40]))
