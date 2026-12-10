# -*- coding: utf-8 -*-
"""Замер чисел поверхности: инструменты MCP, операции фасада, подкоманды CLI.

Считается ТЕМИ ЖЕ образцами, что у чекера (tools/Invoke-ProjectDoctrine.ps1,
проверка Test-DocumentedNumbers), иначе документ и проверка разойдутся.
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

mcp = (ROOT / "src" / "ragraf" / "mcp_server.py").read_text(encoding="utf-8")
tools = sorted({m for m in re.findall(r'"name":\s*"(ragraf_[a-z_]+)"', mcp)})

facade = (ROOT / "src" / "ragraf" / "facade.py").read_text(encoding="utf-8")
ops = sorted({m for m in re.findall(r"(?m)^\s*def (op_[a-z_]+)\(", facade)})

cli = (ROOT / "src" / "ragraf" / "cli.py").read_text(encoding="utf-8")
subs = sorted(set(re.findall(r'(?m)^\s*p[a-z]+ = sub\.add_parser\(\s*\n?\s*"([a-z_]+)"', cli)))

print("инструментов MCP:", len(tools))
print("операций фасада:", len(ops))
print("подкоманд CLI:", len(subs))
print("брокер в инструментах:", [t for t in tools if "broker" in t])
print("брокер в операциях:", [o for o in ops if "broker" in o])
