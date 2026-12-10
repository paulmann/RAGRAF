"""Перенос адресов после сдвига кода в X4 (по замеру, не «на глаз»).

Сдвинулось: `cli.py` (+4 строки в разборе), `mcp_server.py` (+~27 строк схемы и
подсказок нового инструмента). Каждый адрес правится по образцу с прежним числом,
и скрипт сообщает, если образец не найден ровно один раз.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    # AGENTS.md: реестр пишется из всех путей (вызов в cli.py).
    ("AGENTS.md", "(`src/ragraf/cli.py:439`,", "(`src/ragraf/cli.py:443`,"),
    # AGENTS.md: отказ операций среза при неполном режиме.
    ("AGENTS.md", "`src/ragraf/cli.py:94`.", "`src/ragraf/cli.py:98`."),
    # AGENTS.md: три диапазона mcp_server.py — список ресурсов, подсказки, схема ответа.
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2762-2840`",
     "`src/ragraf/mcp_server.py:2785-2833`"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2915-2945`",
     "`src/ragraf/mcp_server.py:2945-2990`"),
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2096-2110`",
     "`src/ragraf/mcp_server.py:2130-2150`"),
    # AGENTS-context.md: схема машинного ответа.
    ("docs/AGENTS-context.md", "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2120`)",
     "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2147`)"),
    # AGENT-INTEGRATIONS.md: сторож в фасаде и подпись MCP-сервера.
    ("docs/03_implementation/AGENT-INTEGRATIONS.md", "`src/ragraf/mcp_server.py:2284`",
     "`src/ragraf/mcp_server.py:2311`"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец встречается {count} раз: {old[:60]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[-42:]} -> {new[-42:]}")
