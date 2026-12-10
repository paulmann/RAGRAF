# -*- coding: utf-8 -*-
"""Путь клона в документе поставки заменён нейтральным: правило paths запрещает
пути внутрь приватного дерева автора (измерено проверяльщиком: сегмент
RAGRAF-publish-i27 попадал в поставку)."""
from __future__ import annotations
import sys
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
OLD = "клон в песочнице\n`C:\\AutoClaw\\RAGRAF-publish-i27\\RAGRAF` (`git clone`, затем"
NEW = "клон публикации вне живого дерева\n(`git clone`, затем"
text = DOC.read_text(encoding="utf-8")
hits = text.count(OLD)
if hits != 1:
    print(f"[FAIL] анкор встречается {hits} раз(а)")
    sys.exit(1)
DOC.write_text(text.replace(OLD, NEW), encoding="utf-8", newline="\n")
print("[ok] путь клона заменён нейтральным описанием")
