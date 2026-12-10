"""Действующие числа в паспорте и контексте: 74 операции, 81 инструмент.

Правится только ДЕЙСТВУЮЩЕЕ число. Исторические («было 68», «до этапа — 60»)
остаются: они описывают прошлое и меняются только вместе со своей причиной.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    ("AGENTS.md",
     "- работа идёт через фасад (`src/ragraf/facade.py`, 72 операции `op_*`) и",
     "- работа идёт через фасад (`src/ragraf/facade.py`, 74 операции `op_*`) и"),
    ("AGENTS.md",
     "MCP-сервер (`src/ragraf/mcp_server.py`, 79 инструментов с префиксом `ragraf_`);",
     "MCP-сервер (`src/ragraf/mcp_server.py`, 81 инструмент с префиксом `ragraf_`);"),
    ("docs/AGENTS-context.md",
     "**72 операции фасада, 79 инструментов MCP**",
     "**74 операции фасада, 81 инструмент MCP**"),
    ("docs/AGENTS-context.md",
     "2. **Числа операций: действующие и исторические.** Действующие — 79 инструментов MCP\n   и 72 операции фасада",
     "2. **Числа операций: действующие и исторические.** Действующие — 81 инструмент MCP\n   и 74 операции фасада"),
    ("docs/AGENTS-context.md",
     "`query` (72 операции), `status`",
     "`query` (74 операции), `status`"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {rel}: образцов {count}: {old[:60]!r}")
        continue
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено «{new.splitlines()[0][:50]}»")
