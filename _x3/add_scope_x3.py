"""Добавить документ X3 в область проверки адресов."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
text = p.read_text(encoding="utf-8")
old = '    "docs/03_implementation/AGENT-INTEGRATIONS.md",\n'
new = old + '    "docs/03_implementation/CONTRACT-ANCHORS.md",\n'
assert text.count(old) == 1, text.count(old)
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("ok")
