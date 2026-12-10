# -*- coding: utf-8 -*-
"""Проба байтов: строка чисел в ru-README и образец в генераторе (без догадок)."""
from __future__ import annotations

from pathlib import Path

RU = Path(r"C:\AutoClaw\RAGRAF\community\README.ru.md")
MAKER = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i22\make_translations_json.py")
JSON = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\translations.json")

text = RU.read_text(encoding="utf-8")
for needle in ("RAGRAF", "индекс", "файлов"):
    print(f"{needle!r}: позиций {text.count(needle)}")

line = next((l for l in text.splitlines() if "файлов" in l), "")
print("строка с 'файлов':", repr(line[:200]))

print("--- образец в генераторе")
for candidate in MAKER.read_text(encoding="utf-8").splitlines():
    if "файлов — " in candidate:
        print(repr(candidate))

print("--- образец в JSON")
raw = JSON.read_text(encoding="utf-8")
for candidate in raw.splitlines():
    if "файлов — " in candidate:
        print(repr(candidate))
