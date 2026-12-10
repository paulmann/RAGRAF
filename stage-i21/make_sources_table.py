# -*- coding: utf-8 -*-
"""Копия инструмента пересчёта таблицы источников с метками этапа И21.

Один экземпляр логики, а не второй: файл берётся из `stage-i20/sources_table.py`
и меняется только в трёх местах — название этапа, путь песочницы по умолчанию и
описание в заголовке.
"""
from __future__ import annotations

from pathlib import Path

SOURCE = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i20\sources_table.py")
TARGET = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i21\sources_table.py")

text = SOURCE.read_text(encoding="utf-8")

replacements = [
    (
        'f"({now:%Y-%m-%d %H:%M} MSK, «этап И20 — переводы объявлены: русское зеркало "\n'
        '            "и частичные переводы»),",',
        'f"({now:%Y-%m-%d %H:%M} MSK, «этап И21 — состояние переводов стало проверкой "\n'
        '            "33-й проверки чекера»),",',
    ),
    ("ragraf-pub-i20", "ragraf-pub-i21"),
]

for old, new in replacements:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: место найдено {count} раз: {old[:60]!r}")
    text = text.replace(old, new, 1)

TARGET.write_bytes(text.encode("utf-8"))
print(f"создан: {TARGET} ({len(text.encode('utf-8'))} б)")
