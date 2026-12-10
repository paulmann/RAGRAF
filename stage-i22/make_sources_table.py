# -*- coding: utf-8 -*-
"""Копия инструмента пересчёта таблицы источников с метками этапа И23.

Один экземпляр логики, а не второй: файл берётся из `stage-i21/sources_table.py`,
меняются ровно три вещи — название этапа, путь песочницы по умолчанию и текст в
заголовке блока публикации.
"""
from __future__ import annotations

from pathlib import Path

SOURCE = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i21\sources_table.py")
TARGET = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i22\sources_table.py")

text = SOURCE.read_text(encoding="utf-8")

replacements = [
    (
        'f"({now:%Y-%m-%d %H:%M} MSK, «этап И21 — состояние переводов стало проверкой "\n'
        '            \"33-й проверки чекера»),\",',
        'f"({now:%Y-%m-%d %H:%M} MSK, «этап И23 — основной README.md переведён на "\n'
        '            \"английский, ru и de объявлены полными переводами»),\",',
    ),
    ("ragraf-pub-i21", "ragraf-pub-i23"),
    (
        'REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\\AutoClaw\\RAGRAF"))',
        'REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\\AutoClaw\\RAGRAF"))',
    ),
]

for old, new in replacements:
    if old == new:
        continue
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: место найдено {count} раз: {old[:60]!r}")
    text = text.replace(old, new, 1)

TARGET.write_bytes(text.encode("utf-8"))
print(f"создан: {TARGET} ({len(text.encode('utf-8'))} б)")
