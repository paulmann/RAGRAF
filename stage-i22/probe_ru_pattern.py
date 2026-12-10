# -*- coding: utf-8 -*-
"""Проба: что на самом деле лежит в строке чисел русского README и что видит образец."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

text = (ROOT / "community/README.ru.md").read_text(encoding="utf-8")
index = text.find("RAGRAF:")
print("позиция 'RAGRAF:':", index)
if index >= 0:
    snippet = text[max(0, index - 40): index + 70]
    print("вокруг:", repr(snippet))

data = json.loads((ROOT / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))
ru = next(state for state in data["states"] if state["language"] == "ru")
pattern = ru["numbers_pattern"]
print("образец:", repr(pattern))
print("совпадает:", bool(re.search(pattern, text)))

probe = r"файлов — ([\d ]+?), узлов — ([\d ]+?), рёбер — ([\d ]+)"
print("проба простым образцом:", bool(re.search(probe, text)))
