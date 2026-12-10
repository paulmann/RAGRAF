"""Числа поверхности в alt-строках и прозе: 79 → 81 инструмент, 72 → 74 операции.

Правится только ДЕЙСТВУЮЩЕЕ число. Исторические снимки («28 корпусов»,
«7 527 файлов») не трогаются: у них своя дата и своя причина.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    # alt-строки социальной картинки (шесть языков)
    ("README.md", "for LLM agents: 79 MCP tools,", "for LLM agents: 81 MCP tools,"),
    ("community/README.ru.md", "LLM-агентов: 79 инструментов MCP,",
     "LLM-агентов: 81 инструмент MCP,"),
    ("community/README.de.md", ": 79 MCP-Werkzeuge,", ": 81 MCP-Werkzeuge,"),
    ("community/README.es.md", ": 79 herramientas MCP,", ": 81 herramientas MCP,"),
    ("community/README.zh.md", "：79 个 MCP 工具、", "：81 个 MCP 工具、"),
    ("community/README.hi.md", ": 79 MCP टूल,", ": 81 MCP टूल,"),
    # проза документов
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "сервер отдаёт **79 инструментов**,\nфасад — 72 операции, CLI — 26 подкоманд",
     "сервер отдаёт **81 инструмент**,\nфасад — 74 операции, CLI — 26 подкоманд"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "сервер отдаёт **79 инструментов**, фасад —\n72 операции, CLI — 26 подкоманд.",
     "сервер отдаёт **81 инструмент**, фасад —\n74 операции, CLI — 26 подкоманд."),
    ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
     "`Test-DocumentedNumbers`: 79 инструментов MCP, 72 операции фасада, 26 подкоманд",
     "`Test-DocumentedNumbers`: 81 инструмент MCP, 74 операции фасада, 26 подкоманд"),
    ("docs/05_article/RAGRAF_ARTICLE.md",
     'subgraph FACADE["Фасад: 72 операции"]',
     'subgraph FACADE["Фасад: 74 операции"]'),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {rel}: образцов {count}: {old[:60]!r}")
        continue
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено")
