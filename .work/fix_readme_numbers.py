# -*- coding: utf-8 -*-
"""Числа поверхности 77/84 в README там, где разметка не перегенерировалась.

Причина: шаблоны русского README лежат в `community/README.ru.md`, которого в
опубликованном дереве нет, поэтому `surface_gen.py --write` обновил только
английский файл. Правка идёт по точным строкам с проверкой «ровно одно
совпадение», чтобы промах не проходил молча.
"""
import pathlib

edits = [
    ("README.md",
     "knowledge base over source code for LLM agents: 83 MCP tools",
     "knowledge base over source code for LLM agents: 84 MCP tools"),
    ("README.ru.md",
     "база знаний о коде для LLM-агентов: 83 инструмента MCP",
     "база знаний о коде для LLM-агентов: 84 инструмента MCP"),
    ("README.ru.md",
     "<!-- surface:ops_heading -->**76 операций** над репозиторием<!-- /surface:ops_heading -->",
     "<!-- surface:ops_heading -->**77 операций** над репозиторием<!-- /surface:ops_heading -->"),
    ("README.ru.md",
     "<!-- surface:tools_mcp -->**83 инструмента MCP** (`ragraf_*`)<!-- /surface:tools_mcp -->",
     "<!-- surface:tools_mcp -->**84 инструмента MCP** (`ragraf_*`)<!-- /surface:tools_mcp -->"),
    ("README.ru.md",
     "<!-- surface:figures -->**76 операций** фасада, **83 инструмента MCP**",
     "<!-- surface:figures -->**77 операций** фасада, **84 инструмента MCP**"),
]

for rel, old, new in edits:
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    print(f"{rel}: совпадений {count} — {old[:48]}")
    if count != 1:
        raise SystemExit("правка остановлена: ожидалось ровно одно совпадение")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("готово")
