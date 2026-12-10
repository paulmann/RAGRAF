# -*- coding: utf-8 -*-
"""Уборка песочниц этапа И25 с защитой от промаха по пути.

Удаляются только каталоги, которые создал этот этап, и только по точным именам
внутри `.ragraf`. Правило 0.0 требует необратимую операцию сначала проверить:
здесь проверка встроена — путь обязан начинаться с `<дерево>\\.ragraf\\` и
содержать `ragraf-i25-`, иначе отказ. После удаления сверяются байты живых
файлов этапа: уборка не имеет права их затронуть.

Запуск: python cleanup_i25.py [--dry]
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
ROOT = LIVE / ".ragraf"
TARGETS = [ROOT / "ragraf-i25-sandbox", ROOT / "ragraf-i25-empty"]
WATCHED = [
    LIVE / "community" / "README.hi.md",
    LIVE / "docs" / "03_implementation" / "translations.json",
    LIVE / "docs" / "03_implementation" / "RELEASE-SOURCES.md",
]

dry = "--dry" in sys.argv
before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in WATCHED}
print("байты живых файлов до уборки:", {k: v[:12] for k, v in before.items()})

for target in TARGETS:
    resolved = target.resolve()
    if ROOT.resolve() not in resolved.parents:
        print(f"ОТКАЗ: {resolved} не внутри {ROOT.resolve()} — удаление запрещено")
        sys.exit(2)
    if "ragraf-i25-" not in resolved.name:
        print(f"ОТКАЗ: имя {resolved.name} не песочница этапа И25")
        sys.exit(2)
    if not target.exists():
        print(f"нет {target.name} — убирать нечего")
        continue
    count = sum(1 for p in target.rglob("*") if p.is_file())
    print(f"{target.name}: файлов {count}, {'репетиция' if dry else 'удаляется'}")
    if not dry:
        shutil.rmtree(target)

after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in WATCHED}
print("байты живых файлов после уборки:", {k: v[:12] for k, v in after.items()})
ok = before == after
print("живые файлы не тронуты:", ok)
print("песочницы остались:", [t.name for t in TARGETS if t.exists()])
sys.exit(0 if ok else 1)
