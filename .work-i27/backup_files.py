#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Резервная копия файлов живого дерева ПЕРЕД правкой — вне дерева проекта.

Копии кладутся в C:\\AutoClaw\\RAGRAF-edit-backups\\<метка>\\ с сохранением
относительных путей и SHA256SUMS.txt: правка без копии необратима, а git в живом
дереве нет вовсе.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(r"C:\AutoClaw\RAGRAF-edit-backups") / "20261027-i27"

FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
    "docs/03_implementation/translations.json",
    "docs/03_implementation/RELEASE-SOURCES.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/AGENTS-context.md",
    "AGENTS.md",
    "tools/Invoke-ProjectDoctrine.ps1",
]


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for relative in FILES:
        source = LIVE / relative
        if not source.is_file():
            print(f"[skip] нет {relative}")
            continue
        target = BACKUP / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        lines.append(f"{digest}  {relative}")
        print(f"[ok] {relative}  {digest[:16]}…")
    (BACKUP / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"копий: {len(lines)}, каталог: {BACKUP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
