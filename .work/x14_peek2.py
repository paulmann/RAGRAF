# -*- coding: utf-8 -*-
"""Какие пары объявлены для строки «командная строка» и что там ожидается."""
import pathlib
import re

tool = pathlib.Path("tools/check_line_refs.py").read_text(encoding="utf-8")
for match in re.finditer(r"anchor=[\"'](\| командная строка[^\"']{0,220})", tool):
    print("якорь:", repr(match.group(1)[:220]))
# Пары вокруг: показать окно перед якорем, чтобы увидеть ref и marker.
index = tool.find("| командная строка")
print(tool[max(0, index - 700):index + 120])
