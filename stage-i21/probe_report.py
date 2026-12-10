# -*- coding: utf-8 -*-
"""Точные адреса для отчёта: где что теперь стоит."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")


def find(name: str, needle: str) -> int:
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines, 1):
        if needle in line:
            return index
    return 0


queries = [
    ("tools/Invoke-ProjectDoctrine.ps1", "33 проверки — ровно столько"),
    ("tools/Invoke-ProjectDoctrine.ps1", "function Test-TranslationStates"),
    ("tools/Invoke-ProjectDoctrine.ps1", "$script:CheckFunctions = @("),
    ("tools/Invoke-ProjectDoctrine.ps1", "'Test-TranslationStates'"),
    ("tools/release/manifest.toml", "assets/social-preview.png"),
    ("tools/check_bom_crlf.py", "tools/check_translations.py"),
    ("AGENTS.md", "checks: 33"),
    ("AGENTS.md", "Invoke-ProjectDoctrine.ps1:2980"),
    ("docs/AGENTS-context.md", "**33 проверки**"),
    ("docs/AGENTS-context.md", "Test-TranslationStates"),
    ("docs/AGENTS-context.md", "Invoke-ProjectDoctrine.ps1:2980"),
    ("docs/03_implementation/HARNESS_INTEGRATION.md", "чекер — 33 проверки"),
    ("docs/03_implementation/EDITIONS-PRO.md", "Чекер — **33 проверки**"),
    ("docs/skills/ragraf-core/reference/repair.md", "33 проверки**"),
    ("docs/03_implementation/RELEASE-SOURCES.md", "Состояние перевода — проверяемое свойство"),
    ("docs/03_implementation/RELEASE-SOURCES.md", "Публичный `main` на момент сверки"),
    ("README.md", "859 файлов"),
    ("community/README.ru.md", "русская копия основного документа"),
    ("community/README.de.md", "Diese Übersetzung ist unvollständig"),
    ("community/README.es.md", "Esta traducción está incompleta"),
    ("community/README.hi.md", "यह अनुवाद अधूरा है"),
    ("community/README.zh.md", "本译本不完整"),
    ("community/README.de.md", "assets/social-preview.png"),
]
for name, needle in queries:
    print(f"{name}:{find(name, needle)} — {needle[:50]}")

image = ROOT / "assets/social-preview.png"
print(f"\nassets/social-preview.png: {image.stat().st_size} б, sha256 {hashlib.sha256(image.read_bytes()).hexdigest()}")
tool = ROOT / "tools/check_translations.py"
print(f"tools/check_translations.py: {tool.stat().st_size} б, sha256 {hashlib.sha256(tool.read_bytes()).hexdigest()}")

for name in ["README.md", "community/README.ru.md"]:
    print(f"{name}: строк {len((ROOT / name).read_text(encoding='utf-8').splitlines())}")
