#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка формы ссылки в RELEASE-SOURCES.md: «(строка N)» вместо «файл:N»."""

from pathlib import Path

PATH = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
OLD = (
    "Прежние проверки видели только ОТНОСИТЕЛЬНЫЕ цели: `tools/check_translations.py:227`\n"
    "(`relative_targets`) отбрасывает всё, что начинается"
)
NEW = (
    "Прежние проверки видели только ОТНОСИТЕЛЬНЫЕ цели: функция `relative_targets` в\n"
    "`tools/check_translations.py` (строка 227) отбрасывает всё, что начинается"
)

text = PATH.read_text(encoding="utf-8")
count = text.count(OLD)
if count != 1:
    raise SystemExit(f"ОСТАНОВ: фрагмент встретился {count} раз(а)")
PATH.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
print("правка применена: RELEASE-SOURCES.md")
