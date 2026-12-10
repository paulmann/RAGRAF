# -*- coding: utf-8 -*-
"""X13 (шаг 4): якоря пар — чтение маркера из СВОЕГО документа (шаг 3 читал не тот)."""
import pathlib
import re

tool = pathlib.Path("tools/check_line_refs.py")
tool_text = tool.read_text(encoding="utf-8")

targets = [
    ("docs/03_implementation/DELIVERY-MAP.md", "| 6 | Пиннинг подписи операций"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, неизвестный инструмент |"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, ошибка аргументов |"),
]

for doc_path, marker in targets:
    lines = pathlib.Path(doc_path).read_text(encoding="utf-8").splitlines()
    found = [line for line in lines if marker in line]
    if len(found) != 1:
        raise SystemExit(f"{doc_path}: {marker!r} найден {len(found)} раз")
    current = found[0]
    pattern = re.compile(r"""anchor=["']""" + re.escape(marker) + r"""[^"']*["']""")
    matches = pattern.findall(tool_text)
    print(f"{doc_path}: якорей {len(matches)}")
    if not matches:
        raise SystemExit(f"якорь не найден: {marker}")
    for item in set(matches):
        quote = '"' if item.startswith('anchor="') else "'"
        tool_text = tool_text.replace(item, f"anchor={quote}{current}{quote}")

tool.write_text(tool_text, encoding="utf-8", newline="\n")
print("якоря записаны")
