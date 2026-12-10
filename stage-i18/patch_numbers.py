# -*- coding: utf-8 -*-
"""Числа поверхности после этапа И18: 52 → 54 операции, 59 → 61 инструмент.

Замер (tools/measure_surface.py, те же образцы, что у чекера): инструментов MCP
61, операций фасада 54, подкоманд CLI 21 (не менялось). Документы текущего
состояния обязаны называть действующие числа: отставшее число читается как
измерение.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

PATCHES: list[tuple[str, list[tuple[str, str]]]] = [
    ("README.md", [
        ("**52 операции** над репозиторием",
         "**54 операции** над репозиторием"),
        ("**52 операции** фасада, **59 инструментов MCP**",
         "**54 операции** фасада, **61 инструмент MCP**"),
    ]),
    ("AGENTS.md", [
        ("`src/ragraf/facade.py`, 52 операции `op_*`",
         "`src/ragraf/facade.py`, 54 операции `op_*`"),
    ]),
    ("docs/AGENTS-context.md", [
        ("**52 операции фасада, 59 инструментов MCP**",
         "**54 операции фасада, 61 инструмент MCP**"),
        ("`query` (52 операции)", "`query` (54 операции)"),
    ]),
    ("docs/03_implementation/HARNESS_INTEGRATION.md", [
        ("фасад — 52 операции, CLI — 21 подкоманда",
         "фасад — 54 операции, CLI — 21 подкоманда"),
    ]),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md", [
        ("| Что даёт | все 13 подкоманд и 22 операции | 24 операции как инструменты |",
         "| Что даёт | все 21 подкоманда и 54 операции | 61 операция как инструменты |"),
        ("52 операции, CLI — 21 подкоманда.",
         "54 операции, CLI — 21 подкоманда."),
    ]),
    ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md", [
        ("59 инструментов MCP, 52 операции фасада",
         "61 инструмент MCP, 54 операции фасада"),
    ]),
    ("docs/05_article/RAGRAF_ARTICLE.md", [
        ('subgraph FACADE["Фасад: 52 операции"]',
         'subgraph FACADE["Фасад: 54 операции"]'),
    ]),
]


def main() -> int:
    for relative, pairs in PATCHES:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8", newline="")
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОШИБКА: {relative}: «{old[:50]}» встречается {count} раз")
                return 2
            text = text.replace(old, new, 1)
        path.write_text(text, encoding="utf-8", newline="")
        print(f"правка: {relative} ({len(pairs)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
