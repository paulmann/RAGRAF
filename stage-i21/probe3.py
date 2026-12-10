# -*- coding: utf-8 -*-
"""Что лежит в корне и совпадает ли корневой README.ru.md с community/README.ru.md."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


for name in ["README.md", "README.ru.md", "community/README.ru.md"]:
    path = ROOT / name
    if not path.is_file():
        print(f"{name}: НЕТ")
        continue
    text = path.read_text(encoding="utf-8")
    print(f"{name}: {len(text.splitlines())} строк, sha {sha(path)[:16]}, размер {path.stat().st_size}")

# где ещё в дереве есть README.<язык>.md
print()
print("=== все файлы README* в дереве (кроме служебных)")
for path in sorted(ROOT.rglob("README*")):
    rel = path.relative_to(ROOT).as_posix()
    if rel.split("/")[0] in {".git", ".ragraf", ".venv", ".tools", ".staging", "node_modules", ".zwork", "archive", "community"}:
        continue
    print(f"  {rel}  ({path.stat().st_size} б)")
