# -*- coding: utf-8 -*-
"""Посмотреть, что именно лежит в документе и в якорях (для сверки побайтово)."""
import pathlib
import re

doc = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md").read_text(encoding="utf-8").splitlines()
for number in range(118, 128):
    print(number + 1, repr(doc[number][:130]))
print("---")
tool = pathlib.Path("tools/check_line_refs.py").read_text(encoding="utf-8")
for match in re.finditer(r"anchor=[\"'](\| (6|MCP)[^\n]{0,120})", tool):
    print(repr(match.group(1)[:130]))
