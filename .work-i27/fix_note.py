# -*- coding: utf-8 -*-
"""Две точные правки записи о публикации: число строк и место клона."""
from __future__ import annotations
import sys
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
EDITS = [
    (
        "Все двадцать три\nстроки таблицы — «да»: расхождений нет.",
        "Все строки основной\nтаблицы — «да»: расхождений нет.",
    ),
    (
        "клон в песочнице\n`%TEMP%\\ragraf-pub-i26` (`git clone`, затем",
        "клон в песочнице\n`C:\\AutoClaw\\RAGRAF-publish-i27\\RAGRAF` (`git clone`, затем",
    ),
]
problems = []
text = DOC.read_text(encoding="utf-8")
for old, new in EDITS:
    hits = text.count(old)
    if hits != 1:
        problems.append(f"анкор встречается {hits} раз(а): {old[:50]!r}")
        continue
    text = text.replace(old, new)
    print(f"[ok] {new[:60]!r}")
if problems:
    for p in problems:
        print(f"[FAIL] {p}")
    sys.exit(1)
DOC.write_text(text, encoding="utf-8", newline="\n")
print("правки внесены")
