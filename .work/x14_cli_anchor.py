# -*- coding: utf-8 -*-
"""X14 (шаг 5): якорь «командная строка» — к текущей строке документа."""
import pathlib
import re

DOC = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
TOOL = pathlib.Path("tools/check_line_refs.py")
lines = DOC.read_text(encoding="utf-8").splitlines()
found = [line for line in lines if "| командная строка |" in line]
if len(found) != 1:
    raise SystemExit(f"строка найдена {len(found)} раз")
current = found[0]
print("в документе:", current[:90])
tool_text = TOOL.read_text(encoding="utf-8")
pattern = re.compile(r"""anchor=["']\| командная строка[^"']*["']""")
matches = pattern.findall(tool_text)
print("якорей:", len(matches))
for item in set(matches):
    quote = '"' if item.startswith('anchor="') else "'"
    tool_text = tool_text.replace(item, f"anchor={quote}{current}{quote}")
TOOL.write_text(tool_text, encoding="utf-8", newline="\n")
print("записано")
