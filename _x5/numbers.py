"""Числа поверхности после X5: 72 операции, 79 инструментов.

Литералы вне маркеров правятся по образцу с проверкой «ровно один раз»: маркеры
пересобирает `surface_gen --write`, а паспорт, контекст, документы интеграции,
статья, навык и alt-тексты баннеров — нет.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    ("AGENTS.md", "71 операция `op_*`", "72 операции `op_*`"),
    ("AGENTS.md", "78 инструментов с префиксом", "79 инструментов с префиксом"),
    ("docs/AGENTS-context.md", "**71 операция фасада, 78 инструментов MCP**",
     "**72 операции фасада, 79 инструментов MCP**"),
    ("docs/AGENTS-context.md", "Все операции фасада (71) проверены",
     "Все операции фасада (72) проверены"),
    ("docs/AGENTS-context.md", "`query` (71 операция)", "`query` (72 операции)"),
    ("docs/AGENTS-context.md", "Действующие — 78 инструментов MCP",
     "Действующие — 79 инструментов MCP"),
    ("docs/AGENTS-context.md", "и 71 операция фасада (`src/ragraf/mcp_server.py`",
     "и 72 операции фасада (`src/ragraf/mcp_server.py`"),
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "сервер отдаёт **78 инструментов**,\nфасад — 71 операция, CLI — 26 подкоманд",
     "сервер отдаёт **79 инструментов**,\nфасад — 72 операции, CLI — 26 подкоманд"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "сервер отдаёт **78 инструментов**, фасад —\n71 операция, CLI — 26 подкоманд.",
     "сервер отдаёт **79 инструментов**, фасад —\n72 операции, CLI — 26 подкоманд."),
    ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
     "78 инструментов MCP, 71 операция фасада, 26 подкоманд",
     "79 инструментов MCP, 72 операции фасада, 26 подкоманд"),
    ("docs/05_article/RAGRAF_ARTICLE.md", 'Фасад: 71 операция', 'Фасад: 72 операции'),
    ("docs/skills/ragraf-core/reference/operations.md", "**71 операцию**",
     "**72 операции**"),
    ("docs/skills/ragraf-core/reference/operations.md", "**78 инструментов**",
     "**79 инструментов**"),
    ("docs/skills/ragraf-core/SKILL.md", "**78 инструментов**", "**79 инструментов**"),
    ("docs/skills/ragraf-core/SKILL.md", "**71 операция**", "**72 операции**"),
    ("README.md", "78 MCP tools", "79 MCP tools"),
    ("community/README.ru.md", "78 инструментов MCP", "79 инструментов MCP"),
    ("community/README.de.md", "78 MCP-Werkzeuge", "79 MCP-Werkzeuge"),
    ("community/README.es.md", "78 herramientas MCP", "79 herramientas MCP"),
    ("community/README.zh.md", "78 个 MCP 工具", "79 个 MCP 工具"),
    ("community/README.hi.md", ": 78 MCP टूल,", ": 79 MCP टूल,"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    if not path.exists():
        print(f"!! нет файла {rel}")
        continue
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец {count} раз: {old[:50]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[:40]} -> {new[:40]}")
