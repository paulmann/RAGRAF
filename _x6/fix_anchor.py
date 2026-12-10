"""Якорь пары записан через \\u-крапления: правится так же, не раскодируясь."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
text = p.read_text(encoding="utf-8")
old = "(`tools/check_all.py:384`)\\","
new = "(`tools/check_all.py:385`)\\","
print("образцов:", text.count(old))
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("check_line_refs: якорь пары обновлён")
