# -*- coding: utf-8 -*-
"""Диагностика: чем фактический блок connectors отличается от ожидаемого."""
from __future__ import annotations

import pathlib

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\edition_baseline.json")
text = TARGET.read_text(encoding="utf-8", newline="")
print("crlf:", text.count("\r\n"), "lf:", text.count("\n"), "len:", len(text))
start = text.find('    {\n      "name": "connectors"')
if start < 0:
    start = text.find('"name": "connectors"')
    print("начало блока не совпало: ищу по имени, found at", start)
    start = text.rfind("    {", 0, start)
print(repr(text[start:start + 600]))
