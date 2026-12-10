# -*- coding: utf-8 -*-
"""Проба вторая: меняется ли число в файле песочницы и что видит проверка по шагам."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = ROOT / ".ragraf" / "ragraf-i23-sandbox"
PROJECT = ROOT / "config" / "ragraf.yaml"
TARGET = SANDBOX / "community" / "README.de.md"

original = TARGET.read_text(encoding="utf-8")
mutated = re.sub(r"(\d)( Dateien)", lambda m: f"{int(m.group(1)) + 1}{m.group(2)}", original, count=1)
print("было 860 Dateien:", original.count("860 Dateien"), " стало 861 Dateien:", mutated.count("861 Dateien"))
TARGET.write_text(mutated, encoding="utf-8")
print("на диске 861 Dateien:", TARGET.read_text(encoding="utf-8").count("861 Dateien"))

applied = subprocess.run(
    [sys.executable, str(SANDBOX / "tools" / "check_translations.py"),
     "--root", str(SANDBOX), "--project", str(PROJECT)],
    capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
)
print("код:", applied.returncode)
for line in (applied.stdout or "").splitlines():
    if "README.de.md" in line:
        print("  ", line)

TARGET.write_text(original, encoding="utf-8")
print("восстановлено, 860 Dateien:", TARGET.read_text(encoding="utf-8").count("860 Dateien"))
