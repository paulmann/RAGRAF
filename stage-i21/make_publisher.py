# -*- coding: utf-8 -*-
"""Копия публикатора И20 под этап И21: меняются только сообщение и метки.

Логика не переписывается: клон → замена дерева собранным → сверка набора с
публичным main (удаления перечисляются) → коммит от имени владельца → быстрая
отправка без --force.
"""
from __future__ import annotations

from pathlib import Path

SOURCE = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i20\publish_i20.py")
TARGET = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i21\publish_i21.py")

text = SOURCE.read_text(encoding="utf-8")
replacements = [
    (
        '"""Публикация собранного дерева в paulmann/RAGRAF (этап И20, без тега).',
        '"""Публикация собранного дерева в paulmann/RAGRAF (этап И21, без тега).',
    ),
    (
        'MESSAGE = (\n'
        '    "docs: переводы README приведены к решению — русское зеркало и частичные переводы"\n'
        ')',
        'MESSAGE = (\n'
        '    "gate: состояние переводов README стало 33-й проверкой, обложка — в поставке"\n'
        ')',
    ),
]

for old, new in replacements:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: место найдено {count} раз: {old[:60]!r}")
    text = text.replace(old, new, 1)

TARGET.write_bytes(text.encode("utf-8"))
print(f"создан: {TARGET} ({len(text.encode('utf-8'))} б)")
