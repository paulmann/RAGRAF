#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Три точные вставки в tools/Invoke-ProjectDoctrine.ps1: 35-я проверка терминологии.

Каждая вставка проверяется на единственное совпадение анкора; файл пишется обратно
в LF без BOM (в дереве он такой и есть).
"""
from __future__ import annotations

import sys
from pathlib import Path

DEFAULT = Path(r"C:\AutoClaw\RAGRAF\tools\Invoke-ProjectDoctrine.ps1")
BLOCK = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i27\Test-Glossary.ps1.txt")

HEADER_OLD = "    34 проверки — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"
HEADER_NEW = "    35 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"

PARAGRAPH_ANCHOR = ".PARAMETER ProjectRoot"
PARAGRAPH_NEW = """    27.10.2026 добавлена проверка терминологии переводов (Test-Glossary): термин
    основного документа назван в каждом переводе одним из разрешённых слов, и
    объявлено это ДАННЫМИ (docs/03_implementation/glossary.json), а не словарём в
    коде. Граница та же, что у состояний переводов: проверяется слово, а не смысл
    фразы, — зелёный результат не означает «перевод верен».

.PARAMETER ProjectRoot"""

REGISTRY_ANCHOR = "$script:CheckFunctions = @(\n"
REGISTRY_TAIL = "    'Test-TranslationStates'\n)"
REGISTRY_NEW_TAIL = "    'Test-TranslationStates'\n    'Test-Glossary'\n)"


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    text = target.read_text(encoding="utf-8")
    problems: list[str] = []

    for name, anchor in (
        ("шапка", HEADER_OLD), ("абзац", PARAGRAPH_ANCHOR), ("реестр", REGISTRY_TAIL),
    ):
        hits = text.count(anchor)
        if hits != 1:
            problems.append(f"анкор «{name}» встречается {hits} раз(а), а должен ровно один")

    block = BLOCK.read_text(encoding="utf-8")
    if "function Test-Glossary {" not in block:
        problems.append("во вставляемом блоке нет объявления функции Test-Glossary")

    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        return 1

    text = text.replace(HEADER_OLD, HEADER_NEW)
    text = text.replace(PARAGRAPH_ANCHOR, PARAGRAPH_NEW)
    text = text.replace(REGISTRY_TAIL, REGISTRY_NEW_TAIL)
    if REGISTRY_ANCHOR not in text:
        print("[FAIL] реестр проверок не найден после правки")
        return 1
    text = text.replace(REGISTRY_ANCHOR, block + REGISTRY_ANCHOR)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"[ok] {target}: шапка 34→35, абзац о новой проверке, функция и строка реестра")
    print(f"     размер: {len(text.encode('utf-8'))} байт")
    return 0


if __name__ == "__main__":
    sys.exit(main())
