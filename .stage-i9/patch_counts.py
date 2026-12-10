"""Привести объявленные числа поверхности к коду: 60→61 операция, 67→68 инструментов, 21→22 подкоманды.

Числа берутся из `tools/surface_counts.py`, а не из головы. Правка идёт по
ТОЧНЫМ строкам, и каждая проверяется на ожидаемое число вхождений: молчаливая
замена «где-то ещё» — это как раз тот дефект, из-за которого числа расходятся
между шестью документами.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS: dict[str, list[tuple[str, str, int]]] = {
    "README.md": [
        ("**67 MCP tools**, **21** CLI subcommands", "**68 MCP tools**, **22** CLI subcommands", 1),
        ("67 MCP tools", "68 MCP tools", 2),
        ("**60 operations**", "**61 operations**", 2),
    ],
    "community/README.ru.md": [
        ("**67 инструмент MCP**, **21** подкоманда CLI",
         "**68 инструмент MCP**, **22** подкоманды CLI", 1),
        ("67 инструмент MCP", "68 инструмент MCP", 2),
        ("**60 операции**", "**61 операция**", 2),
    ],
    "community/README.de.md": [
        ("**67 MCP-Werkzeuge**, **21**", "**68 MCP-Werkzeuge**, **22**", 1),
        ("67 MCP-Werkzeuge", "68 MCP-Werkzeuge", 2),
        ("**60 Operationen**", "**61 Operationen**", 2),
    ],
    "community/README.es.md": [
        ("**67 herramientas MCP**, **21**", "**68 herramientas MCP**, **22**", 1),
        ("67 herramientas MCP", "68 herramientas MCP", 2),
        ("**60 operaciones**", "**61 operaciones**", 2),
    ],
    "community/README.hi.md": [
        ("**67 MCP टूल**, **21**", "**68 MCP टूल**, **22**", 1),
        ("67 MCP टूल", "68 MCP टूल", 2),
        ("**60 ऑपरेशन**", "**61 ऑपरेशन**", 2),
    ],
    "community/README.zh.md": [
        ("**67 个 MCP 工具**、**21**", "**68 个 MCP 工具**、**22**", 1),
        ("67 个 MCP 工具", "68 个 MCP 工具", 2),
        ("**60 个操作**", "**61 个操作**", 2),
    ],
    "AGENTS.md": [
        ("`src/ragraf/facade.py`, 60 операций `op_*`", "`src/ragraf/facade.py`, 61 операция `op_*`", 1),
        ("`src/ragraf/mcp_server.py`, 67 инструментов с префиксом",
         "`src/ragraf/mcp_server.py`, 68 инструментов с префиксом", 1),
        ("у CLI 21 подкоманда", "у CLI 22 подкоманды", 1),
    ],
    "docs/AGENTS-context.md": [
        ("**60 операций фасада, 67 инструментов MCP**",
         "**61 операция фасада, 68 инструментов MCP**", 1),
        ("Все 60 операций фасада", "Все 61 операция фасада", 1),
        ("67 инструментов с префиксом", "68 инструментов с префиксом", 1),
        ("**CLI.** 21 подкоманда:", "**CLI.** 22 подкоманды:", 1),
        ("`query` (60 операций)", "`query` (61 операция)", 1),
    ],
    "docs/05_article/RAGRAF_ARTICLE.md": [
        ('subgraph FACADE["Фасад: 60 операции"]', 'subgraph FACADE["Фасад: 61 операция"]', 1),
    ],
    "docs/03_implementation/INTEGRATION.md": [
        ("Сервер объявляет **67 инструментов**", "Сервер объявляет **68 инструментов**", 1),
    ],
    "docs/03_implementation/HARNESS_INTEGRATION.md": [
        ("сервер отдаёт **67 инструментов**,", "сервер отдаёт **68 инструментов**,", 1),
        ("фасад — 60 операции, CLI — 21 подкоманда",
         "фасад — 61 операция, CLI — 22 подкоманды", 1),
    ],
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md": [
        ("сервер отдаёт **67 инструментов**, фасад —", "сервер отдаёт **68 инструментов**, фасад —", 1),
        ("60 операций, CLI — 21 подкоманда", "61 операция, CLI — 22 подкоманды", 1),
    ],
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md": [
        ("67 инструментов MCP, 60 операций фасада, 21 подкоманда",
         "68 инструментов MCP, 61 операция фасада, 22 подкоманды", 1),
    ],
    "docs/00_plan/PLAN.md": [
        ("| поверхности | **60** операций фасада, **67** инструментов MCP, 21 подкоманда CLI",
         "| поверхности | **61** операция фасада, **68** инструментов MCP, 22 подкоманды CLI", 1),
    ],
}


def main() -> int:
    problems: list[str] = []
    changed = 0
    for rel, edits in EDITS.items():
        path = ROOT / rel
        if not path.is_file():
            problems.append(f"нет файла {rel}")
            continue
        text = path.read_text(encoding="utf-8")
        original = text
        for old, new, expected in edits:
            count = text.count(old)
            if count != expected:
                problems.append(f"{rel}: {old[:48]!r} — вхождений {count}, ожидалось {expected}")
                continue
            text = text.replace(old, new)
        if text != original:
            path.write_text(text, encoding="utf-8", newline="\n")
            changed += 1
            print(f"обновлён {rel}")
    for problem in problems:
        print(f"СТОП: {problem}")
    print(f"файлов изменено: {changed}, проблем: {len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
