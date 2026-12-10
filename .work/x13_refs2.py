# -*- coding: utf-8 -*-
"""X13 (шаг 2): якоря пар в двойных кавычках — по текущей строке документа."""
import pathlib
import re

tool = pathlib.Path("tools/check_line_refs.py")
tool_text = tool.read_text(encoding="utf-8")
patterns = {
    "docs/03_implementation/CONTRACT-PIN.md": ["| MCP, неизвестный инструмент |",
                                              "| MCP, ошибка аргументов |"],
    "docs/03_implementation/DELIVERY-MAP.md": ["| 6 | Пиннинг подписи операций"],
}

for doc_path, markers in patterns.items():
    doc = pathlib.Path(doc_path)
    lines = doc.read_text(encoding="utf-8").splitlines()
    for marker in markers:
        found = [line for line in lines if marker in line]
        if len(found) != 1:
            raise SystemExit(f"{doc_path}: признак {marker!r} найден {len(found)} раз")
        new_line = found[0]
        pattern = re.compile(r'anchor="' + re.escape(marker) + r'[^"]*"')
        old = pattern.findall(tool_text)
        if not old:
            raise SystemExit(f"якорь не найден: {marker}")
        for item in set(old):
            tool_text = tool_text.replace(item, 'anchor="' + new_line + '"')
        print(f"{doc_path}: якорей {len(old)} → текущая строка")

tool.write_text(tool_text, encoding="utf-8", newline="\n")
print("готово")
