"""Точная правка оставшихся адресов: документы и объявления пар вместе."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# (файл, старый фрагмент, новый фрагмент)
PAIRS = [
    ("docs/AGENTS-context.md", "`src/ragraf/mcp_server.py:2224`",
     "`src/ragraf/mcp_server.py:2285`"),
    ("docs/AGENTS-context.md", "(`src/ragraf/indexer.py:488`), а прежний текст",
     "(`src/ragraf/indexer.py:1841-1846`), а прежний текст"),
    ("docs/AGENTS-context.md", "(`src/ragraf/cli.py:33`, `:632-652`)",
     "(`src/ragraf/cli.py:33`, `:686-708`)"),
    ("docs/AGENTS-context.md", "(`tools/check_all.py:348`), а наборы",
     "(`tools/check_all.py:351`), а наборы"),
    ("docs/03_implementation/QUALITY-CASES.md", "`src/ragraf/quality_cases.py:374`",
     "`src/ragraf/quality_cases.py:384`"),
    ("docs/03_implementation/QUALITY-CASES.md", "`src/ragraf/quality_cases.py:529`",
     "`src/ragraf/quality_cases.py:539`"),
]

TOOL = ROOT / "tools" / "check_line_refs.py"
tool_text = TOOL.read_bytes().decode("utf-8")

for rel, old, new in PAIRS:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    if text.count(old) != 1:
        print(f"[FAIL] {rel}: «{old}» вхождений {text.count(old)}")
        sys.exit(1)
    text = text.replace(old, new)
    target.write_bytes(text.encode("utf-8"))
    print(f"[ok ] {rel}: {old} → {new}")
    if tool_text.count(old) != 1:
        print(f"[FAIL] объявление: «{old}» вхождений {tool_text.count(old)}")
        sys.exit(1)
    tool_text = tool_text.replace(old, new)
    print(f"[ok ] объявление пары обновлено")

TOOL.write_bytes(tool_text.encode("utf-8"))
print("[done]")
