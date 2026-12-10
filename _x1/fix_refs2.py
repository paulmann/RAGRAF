"""Точечные правки ссылок после сдвигов строк (X1)."""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    ("tools/check_line_refs.py", "tools/check_all.py:365", "tools/check_all.py:370"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2921-3080`",
     "`src/ragraf/mcp_server.py:2762-2840`"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2921-3026`",
     "`src/ragraf/mcp_server.py:2915-2945`"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2921-2956`",
     "`src/ragraf/mcp_server.py:2096-2110`"),
    ("docs/AGENTS-context.md", "(`src/ragraf/indexer.py:488-497`)",
     "(`src/ragraf/indexer.py:1826-1840`)"),
    ("docs/AGENTS-context.md", "(`src/ragraf/indexer.py:488-496`)",
     "(`src/ragraf/indexer.py:486-492`)"),
]

for relative, old, new in EDITS:
    path = ROOT / relative
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"MISS {relative}: {count} x {old}")
        continue
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    print(f"OK   {relative}: {old} -> {new}")
