# -*- coding: utf-8 -*-
"""X13 (шаг 3): якоря пар — обе кавычки, текущая строка документа, адрес по замеру."""
import pathlib
import re

DOC = pathlib.Path("docs/03_implementation/DELIVERY-MAP.md")
text = DOC.read_text(encoding="utf-8")
old = "`src/ragraf/pin.py:599` — состояние набора"
new = "`src/ragraf/pin.py:610` — состояние набора"
if text.count(old) != 1:
    raise SystemExit("адрес состояния набора не найден один раз")
DOC.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("DELIVERY-MAP: адрес → pin.py:610")

tool = pathlib.Path("tools/check_line_refs.py")
tool_text = tool.read_text(encoding="utf-8")
lines = DOC.read_text(encoding="utf-8").splitlines()


def doc_line(marker: str) -> str:
    found = [line for line in lines if marker in line]
    if len(found) != 1:
        raise SystemExit(f"строка не найдена однозначно: {marker} ({len(found)})")
    return found[0]


targets = [
    ("docs/03_implementation/DELIVERY-MAP.md", "| 6 | Пиннинг подписи операций"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, неизвестный инструмент |"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, ошибка аргументов |"),
]

for doc_path, marker in targets:
    current = doc_line(marker)
    pattern = re.compile(r"""anchor=["']""" + re.escape(marker) + r"""[^"']*["']""")
    matches = pattern.findall(tool_text)
    print(f"{doc_path}: якорей по признаку {len(matches)}")
    if not matches:
        raise SystemExit(f"якорь не найден: {marker}")
    for item in set(matches):
        quote = '"' if item.startswith('anchor="') else "'"
        tool_text = tool_text.replace(item, f"anchor={quote}{current}{quote}")

tool.write_text(tool_text, encoding="utf-8", newline="\n")
print("якоря записаны")
