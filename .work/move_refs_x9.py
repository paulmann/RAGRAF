# -*- coding: utf-8 -*-
"""Перенести адреса file:line по замеру после правки facade.py и util.py.

Как работает: чекер сам называет, какой ПРИЗНАК ожидался в указанных строках
(«признака «def next_action(...)» в указанных строках нет»). Значит новый адрес
не нужно угадывать: ищем этот признак в файле и подставляем найденный номер —
и в документ, и в якорь пары самого чекера.
"""
from __future__ import annotations

import json
import pathlib
import re

ROOT = pathlib.Path(".")
failures = json.loads(pathlib.Path(".work/after_x9.json").read_text(encoding="utf-8"))["failures"]
MARKER = re.compile(r"признака «(.+?)»")
TOOL = pathlib.Path("tools/check_line_refs.py")
tool_text = TOOL.read_text(encoding="utf-8")
changed = 0

for item in failures:
    if item["kind"] != "wrong_object":
        continue
    match = MARKER.search(item.get("detail") or "")
    if not match:
        continue
    marker = match.group(1)
    target = pathlib.Path(item["ref"])
    if not target.is_file():
        print("нет файла:", target)
        continue
    body = target.read_text(encoding="utf-8", errors="replace").splitlines()
    index = next((n for n, line in enumerate(body) if marker in line), None)
    if index is None:
        print("признак не найден:", target, marker[:60])
        continue
    new_line = index + 1
    doc = pathlib.Path(item["doc"])
    lines = doc.read_text(encoding="utf-8").splitlines()
    if not 1 <= item["line"] <= len(lines):
        continue
    old_text = lines[item["line"] - 1]
    slug = item["ref"].replace("\\", "/")
    pattern = re.compile(re.escape(slug) + r":(\d+)(?:-(\d+))?")
    found = pattern.search(old_text)
    if not found:
        print("адрес не найден в строке:", doc, item["line"], slug)
        continue
    old_line = int(found.group(1))
    if old_line == new_line:
        continue
    new_text = (old_text[:found.start(1)] + str(new_line)
                + old_text[found.end(1):])
    print(f"{doc}:{item['line']}  {slug}:{old_line} -> {new_line}")
    lines[item["line"] - 1] = new_text
    doc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if old_text in tool_text:
        tool_text = tool_text.replace(old_text, new_text)
        changed += 1
    else:
        print("  якорь пары в чекере не совпал с текстом строки")

TOOL.write_text(tool_text, encoding="utf-8", newline="\n")
print("перенесено адресов:", changed)
