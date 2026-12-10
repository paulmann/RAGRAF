# -*- coding: utf-8 -*-
"""Проба: почему изменение числа в de не ловится — что видит проверка."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = ROOT / ".ragraf" / "ragraf-i23-sandbox"
PROJECT = ROOT / "config" / "ragraf.yaml"

data = json.loads((ROOT / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))
de = next(state for state in data["states"] if state["language"] == "de")
pattern = de["numbers_pattern"]
print("образец de:", repr(pattern))

target = SANDBOX / "community" / "README.de.md"
text = target.read_text(encoding="utf-8")
print("совпадений в чистом файле:", len(re.findall(pattern, text)))
print("группы:", re.findall(pattern, text)[:1])

mutated = re.sub(r"(\d)( Dateien)", lambda m: f"{int(m.group(1)) + 1}{m.group(2)}", text, count=1)
target.write_text(mutated, encoding="utf-8")
line = next(l for l in mutated.splitlines() if "Dateien" in l and "Knoten" in l)
print("после порчи:", repr(line[line.find("—"):line.find("(", line.find("—"))][:80]))
print("совпадений после порчи:", len(re.findall(pattern, mutated)))

completed = subprocess.run(
    [sys.executable, str(SANDBOX / "tools" / "check_translations.py"),
     "--root", str(SANDBOX), "--project", str(PROJECT)],
    capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
)
print("код:", completed.returncode)
for out in (completed.stdout or "").splitlines():
    if "README.de.md" in out:
        print("  ", out)

target.write_text(text, encoding="utf-8")
print("файл восстановлен")
