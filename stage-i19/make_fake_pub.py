# -*- coding: utf-8 -*-
"""Подставное «опубликованное дерево» для репетиции режима post.

Кладёт каждый файл обвязки на его путь в поставке — так, как это сделает
настоящая публикация. Нужен, чтобы проверить пересчёт таблицы до пуша.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
PUB = Path(sys.argv[2])

if PUB.exists():
    shutil.rmtree(PUB)
PUB.mkdir(parents=True)

pairs = []
for line in (ROOT / "docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8").splitlines():
    if not line.strip().startswith("|"):
        continue
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) == 6 and cells[0].startswith("community/"):
        pairs.append((cells[0], cells[5]))

for rel, published in pairs:
    src = ROOT / rel
    dst = PUB / published
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)

print(f"подставное дерево: {PUB}, файлов {len(pairs)}")
