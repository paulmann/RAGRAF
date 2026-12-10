# -*- coding: utf-8 -*-
"""Перенос адресов после правки surface.py и mcp_server.py (X6, 10.11.2026)."""
import pathlib

edits = [
    ("docs/03_implementation/STAGES-X1-X6.md",
     "| счёт поверхности из кода (AST, а не регулярка) | `src/ragraf/surface.py:279` |",
     "| счёт поверхности из кода (AST, а не регулярка) | `src/ragraf/surface.py:290` |"),
    ("docs/03_implementation/STAGES-X1-X6.md",
     "| описание операций: параметры и ключи ответа | `src/ragraf/surface.py:134` |",
     "| описание операций: параметры и ключи ответа | `src/ragraf/surface.py:167` |"),
    ("docs/03_implementation/AGENT-INTEGRATIONS.md",
     "`src/ragraf/facade.py:1227`, `src/ragraf/mcp_server.py:2449`",
     "`src/ragraf/facade.py:1227`, `src/ragraf/mcp_server.py:2467`"),
    ("tools/check_line_refs.py",
     "| счёт поверхности из кода (AST, а не регулярка) | `src/ragraf/surface.py:279` |",
     "| счёт поверхности из кода (AST, а не регулярка) | `src/ragraf/surface.py:290` |"),
    ("tools/check_line_refs.py",
     "| описание операций: параметры и ключи ответа | `src/ragraf/surface.py:134` |",
     "| описание операций: параметры и ключи ответа | `src/ragraf/surface.py:167` |"),
    ("tools/check_line_refs.py",
     "`src/ragraf/facade.py:1227`, `src/ragraf/mcp_server.py:2449`",
     "`src/ragraf/facade.py:1227`, `src/ragraf/mcp_server.py:2467`"),
]

for rel, old, new in edits:
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    print(rel, text.count(old), old[:50])
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

# Контроль: у doc-файла адрес перенесён (в чекере — только якоря пар).
