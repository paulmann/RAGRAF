# -*- coding: utf-8 -*-
"""Где лежат копии навыка ragraf-core и что говорит объявление вариантов."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
source = (ROOT / "tools/check_skill_variants.py").read_text(encoding="utf-8")
for line in source.splitlines():
    if "glob" in line or "SKILL_ROOTS" in line or "roots" in line.lower():
        print(line.rstrip())

print()
decl = ROOT / "docs/skills/ragraf-core/VARIANTS.json"
data = json.loads(decl.read_text(encoding="utf-8"))
print("VARIANTS.json:", json.dumps(data, ensure_ascii=False)[:1200])
