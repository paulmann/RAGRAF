# -*- coding: utf-8 -*-
"""Резервные копии файлов этапа И21 в .ragraf/backup-i21/ (копирование, не перенос).

Правило §0.0: перед перезаписью — копия. Файл, которого нет, пропускается с
отметкой, а не создаётся пустым.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = ROOT / ".ragraf" / "backup-i21"

FILES = [
    "tools/Invoke-ProjectDoctrine.ps1",
    "tools/release/manifest.toml",
    "tools/check_bom_crlf.py",
    "AGENTS.md",
    "docs/AGENTS-context.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/EDITIONS-PRO.md",
    "docs/03_implementation/RELEASE-SOURCES.md",
    "docs/skills/ragraf-core/reference/repair.md",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


BACKUP.mkdir(parents=True, exist_ok=True)
lines = ["# Копии файлов до этапа И21 (27.10.2026)", ""]
for name in FILES:
    source = ROOT / name
    if not source.is_file():
        print(f"НЕТ: {name}")
        lines.append(f"- {name}: файла не было")
        continue
    target = BACKUP / name.replace("/", "__")
    shutil.copy2(source, target)
    digest = sha(source)
    print(f"копия: {name} → {target.name}  sha256 {digest[:16]}…  {source.stat().st_size} б")
    lines.append(f"- {name}: {digest}")
(BACKUP / "SHA256SUMS.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print(f"список: {BACKUP / 'SHA256SUMS.md'}")
