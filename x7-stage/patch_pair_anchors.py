"""Перенос адресов в объявлениях пар check_line_refs после правок кода."""

from __future__ import annotations

import pathlib
import sys

TOOL = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
text = TOOL.read_bytes().decode("utf-8")

MAP = [
    ("src/ragraf/facade.py:7503", "src/ragraf/facade.py:7561"),
    ("src/ragraf/facade.py:7512", "src/ragraf/facade.py:7570"),
    ("src/ragraf/mcp_server.py:633", "src/ragraf/mcp_server.py:654"),
    ("src/ragraf/cli.py:2593", "src/ragraf/cli.py:2674"),
    ("src/ragraf/cli.py:993", "src/ragraf/cli.py:1059"),
    ("src/ragraf/mcp_server.py:591", "src/ragraf/mcp_server.py:612"),
    ("src/ragraf/mcp_server.py:612", "src/ragraf/mcp_server.py:633"),
    ("tools/check_all.py:385", "tools/check_all.py:388"),
]

# Порядок важен: 612 -> 633 обязан пройти ДО 591 -> 612, иначе новый адрес
# перезапишется вторым правилом. Поэтому замены идут с временной меткой.
for index, (old, new) in enumerate(MAP):
    if text.count(old) != 1:
        print(f"[FAIL] {old}: вхождений {text.count(old)}")
        sys.exit(1)
    text = text.replace(old, f"@@{index}@@")
for index, (old, new) in enumerate(MAP):
    text = text.replace(f"@@{index}@@", new)
    print(f"[ok ] {old.split('/')[-1]} -> {new.split('/')[-1]}")

TOOL.write_bytes(text.encode("utf-8"))
print("[done]")
