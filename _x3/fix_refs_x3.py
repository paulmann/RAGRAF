"""Перенос девяти адресов `файл:строка` после сдвига кода (X3).

Адреса заменяются по точному образцу с прежним числом; скрипт сообщает, если
образец не найден ровно один раз, — молчаливая замена «по первому совпадению»
уже портила документы (грабли X1).
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    # facade.py: +57 строк ниже op_contract_drift: make_env 2395→2442,
    # _run_guard 2214→2271, запись в calibration 7200→7247.
    ("docs/AGENTS-context.md",
     "`src/ragraf/facade.py:618` — сам конверт, `:2395` — единая точка сборки",
     "`src/ragraf/facade.py:618` — сам конверт, `:2442` — единая точка сборки"),
    ("docs/AGENTS-context.md",
     "(`src/ragraf/facade.py:7200` — запись в `calibration`",
     "(`src/ragraf/facade.py:7247` — запись в `calibration`"),
    ("docs/AGENTS-context.md",
     "гоняет сторожа (`src/ragraf/facade.py:2224`)",
     "гоняет сторожа (`src/ragraf/facade.py:2271`)"),
    ("AGENTS-TRAPS.md",
     "(`src/ragraf/facade.py:2224`)",
     "(`src/ragraf/facade.py:2271`)"),
    # mcp_server.py: +6 строк в схеме ragraf_contract_drift.
    ("docs/AGENTS-context.md",
     "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2113`)",
     "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2120`)"),
    ("docs/03_implementation/AGENT-INTEGRATIONS.md",
     "`src/ragraf/mcp_server.py:2277`",
     "`src/ragraf/mcp_server.py:2283`"),
    # check_all.py: +6 строк в CORE.
    ("docs/AGENTS-context.md",
     "(`tools/check_all.py:333`)",
     "(`tools/check_all.py:339`)"),
    ("AGENTS-TRAPS.md",
     "(`tools/check_all.py:370`)",
     "(`tools/check_all.py:376`)"),
    ("AGENTS-TRAPS.md",
     "`tools/check_all.py:317-336`",
     "`tools/check_all.py:323-342`"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {rel}: образец встречается {count} раз: {old[:70]}")
        continue
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[-45:]} -> {new[-45:]}")
