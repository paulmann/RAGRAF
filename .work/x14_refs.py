# -*- coding: utf-8 -*-
"""X14 (шаг 2): якоря пар и особые адреса — по замеру.

После переноса номеров строк документы изменились, а якоря пар в чекере хранят
ТОЧНЫЙ текст строки. Здесь они приводятся к текущему тексту, и отдельно
поправляются адреса, которые перенос не поймал (нет признака в detail).
"""
import pathlib
import re
import subprocess
import sys

DIRECT = {
    "docs/03_implementation/DELIVERY-MAP.md": [
        ("`src/ragraf/pin.py:610` — состояние набора", "`src/ragraf/pin.py:643` — состояние набора"),
    ],
}

for doc_path, pairs in DIRECT.items():
    path = pathlib.Path(doc_path)
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        print(f"{doc_path}: {count} × {old[:44]}")
        if count == 1:
            text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")

# Якоря пар: признак → текущая строка документа (свой документ для каждого).
TOOL = pathlib.Path("tools/check_line_refs.py")
tool_text = TOOL.read_text(encoding="utf-8")
TARGETS = [
    ("docs/03_implementation/DELIVERY-MAP.md", "| 6 | Пиннинг подписи операций"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, неизвестный инструмент |"),
    ("docs/03_implementation/CONTRACT-PIN.md", "| MCP, ошибка аргументов |"),
]
for doc_path, marker in TARGETS:
    lines = pathlib.Path(doc_path).read_text(encoding="utf-8").splitlines()
    found = [line for line in lines if marker in line]
    if len(found) != 1:
        print(f"пропуск якоря: {doc_path} {marker!r} — найдено {len(found)}")
        continue
    current = found[0]
    pattern = re.compile(r"""anchor=["']""" + re.escape(marker) + r"""[^"']*["']""")
    matches = pattern.findall(tool_text)
    for item in set(matches):
        if item == f'anchor="{current}"' or item == f"anchor='{current}'":
            continue
        quote = '"' if item.startswith('anchor="') else "'"
        tool_text = tool_text.replace(item, f"anchor={quote}{current}{quote}")
    print(f"якорей {len(matches)}: {doc_path} {marker[:32]}")
TOOL.write_text(tool_text, encoding="utf-8", newline="\n")

result = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                        capture_output=True, text=True, encoding="utf-8")
data = __import__("json").loads(result.stdout)
print("после шага:", data["failed"], "провалов,", data["pairs_failed"], "пар")
pathlib.Path(".work/after_x14b.json").write_text(result.stdout, encoding="utf-8")
