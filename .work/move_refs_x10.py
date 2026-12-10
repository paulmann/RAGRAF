# -*- coding: utf-8 -*-
"""Перенести адреса file:line по замеру после правок X10.

Признак берётся из сообщения чекера («признака «…» в указанных строках нет»),
новый адрес — БЛИЖАЙШЕЕ к старому вхождение признака (правка сдвигает строки
на десятки, а не на сотни; первое вхождение может быть объявлением в другом
месте файла — это уже ловилось).
"""
from __future__ import annotations

import json
import pathlib
import re

MARKER = re.compile(r"признака «(.+?)»")
failures = json.loads(pathlib.Path(".work/after_x10.json").read_text(encoding="utf-8"))["failures"]
tool = pathlib.Path("tools/check_line_refs.py")
tool_text = tool.read_text(encoding="utf-8")
moved = 0
skipped: list[str] = []

for item in failures:
    if item["kind"] != "wrong_object":
        continue
    match = MARKER.search(item.get("detail") or "")
    if not match:
        continue
    marker = match.group(1)
    target = pathlib.Path(item["ref"])
    if not target.is_file():
        skipped.append(f"нет файла {target}")
        continue
    body = target.read_text(encoding="utf-8", errors="replace").splitlines()
    candidates = [index + 1 for index, line in enumerate(body) if marker in line]
    if not candidates:
        skipped.append(f"признак не найден: {target} {marker[:40]}")
        continue
    doc = pathlib.Path(item["doc"])
    lines = doc.read_text(encoding="utf-8").splitlines()
    if not 1 <= item["line"] <= len(lines):
        continue
    old_text = lines[item["line"] - 1]
    slug = item["ref"].replace("\\", "/")
    found = re.search(re.escape(slug) + r":(\d+)", old_text)
    if not found:
        skipped.append(f"адрес не найден в строке: {doc}:{item['line']}")
        continue
    old_line = int(found.group(1))
    new_line = min(candidates, key=lambda number: abs(number - old_line))
    if new_line == old_line:
        skipped.append(f"не сдвинулся: {doc}:{item['line']} {slug}")
        continue
    new_text = old_text[:found.start(1)] + str(new_line) + old_text[found.end(1):]
    lines[item["line"] - 1] = new_text
    doc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if old_text in tool_text:
        tool_text = tool_text.replace(old_text, new_text)
    else:
        skipped.append(f"якорь пары не совпал: {doc}:{item['line']}")
    moved += 1
    print(f"{doc}:{item['line']}  {slug}:{old_line} -> {new_line}")

tool.write_text(tool_text, encoding="utf-8", newline="\n")
print("перенесено:", moved)
for note in skipped:
    print("  пропуск:", note)
