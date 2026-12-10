from __future__ import annotations

import pathlib

path = pathlib.Path(r"C:\AutoClaw\RAGRAF\AGENTS.md")
text = path.read_text(encoding="utf-8")
pairs = [
    ("`src/ragraf/facade.py`, 68 операций `op_*`", "`src/ragraf/facade.py`, 70 операций `op_*`"),
    ("`src/ragraf/mcp_server.py`, 75 инструментов", "`src/ragraf/mcp_server.py`, 77 инструментов"),
]
for old, new in pairs:
    print(text.count(old), "x", old)
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("bytes:", len(text.encode("utf-8")))
