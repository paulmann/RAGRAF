"""Возврат адресов, которые пересчёт сдвинул без причины (документы и пары).

Правки X7 не могли сдвинуть строки 618/1069 в фасаде, 1826 в индексаторе,
2388 в mcp_server и 7361 в фасаде: вставки шли ниже (5966, 8411) либо в других
файлах. Эти пары объявлены без авто-проверки объекта, и пересчёт «по ближайшему
признаку» увёл их на чужой объект. Возвращаю и в документе, и в объявлении:
объявление обязано совпадать с текстом документа, иначе проверка валит дерево.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# (текущий текст с уведённым адресом, возвращаемый текст)
DOC_FIXES = {
    "docs/AGENTS-context.md": [
        ("(`src/ragraf/facade.py:2619` — сам конверт, `:2619` — единая точка сборки",
         "(`src/ragraf/facade.py:618` — сам конверт, `:618` — единая точка сборки"),
        ("обёрток (`src/ragraf/facade.py:768`). Фасад объявляет чтение —",
         "обёрток (`src/ragraf/facade.py:1069`). Фасад объявляет чтение —"),
        ("(`src/ragraf/indexer.py:488`), а прежний текст",
         "(`src/ragraf/indexer.py:1826-1840`), а прежний текст"),
    ],
    "docs/03_implementation/AGENT-INTEGRATIONS.md": [
        ("src/ragraf/mcp_server.py:2449", "src/ragraf/mcp_server.py:2388"),
    ],
    "docs/03_implementation/PREFLIGHT.md": [
        ("src/ragraf/facade.py:7388", "src/ragraf/facade.py:7361"),
    ],
}

for rel, pairs in DOC_FIXES.items():
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: «{old[:60]}» вхождений {count}")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: возвращено «{new[-40:]}»")
    target.write_bytes(text.encode("utf-8"))

TOOL = ROOT / "tools" / "check_line_refs.py"
text = TOOL.read_bytes().decode("utf-8")
for rel, pairs in DOC_FIXES.items():
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"[FAIL] объявление пары не найдено: «{old[:60]}»")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] check_line_refs.py: объявление возвращено «{new[-40:]}»")
TOOL.write_bytes(text.encode("utf-8"))
print("[done]")
