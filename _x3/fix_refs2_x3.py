"""Правка объявления пары в check_line_refs.py: адрес в описании сдвинулся."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
text = p.read_text(encoding="utf-8")
old = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:370`)"'
new = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:376`)"'
assert text.count(old) == 1, text.count(old)
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("check_line_refs: объявление пары обновлено")

q = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\AGENT-INTEGRATIONS.md")
t = q.read_text(encoding="utf-8")
old2 = "`src/ragraf/mcp_server.py:2283`"
new2 = "`src/ragraf/mcp_server.py:2284`"
assert t.count(old2) == 1, t.count(old2)
q.write_text(t.replace(old2, new2, 1), encoding="utf-8", newline="\n")
print("AGENT-INTEGRATIONS: 2283 -> 2284")
