"""Добить остаток адресов X5 — все числа взяты замером, а не памятью.

Замер (rg по файлам):
  * `class Envelope` — 618, `def make_env` — 2518, `INSERT INTO calibration` — 7326,
    `def _run_guard` — 2347 (facade.py);
  * `_OUTPUT_SCHEMA` — 2174, `structuredContent` — 2157 (mcp_server.py);
  * `return EXIT_UNAVAILABLE` — 619 (cli.py, внутри проверки кода возврата).
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    # Конверт и точка сборки: автоперенос заменил оба адреса одной строки.
    ("docs/AGENTS-context.md",
     "`src/ragraf/facade.py:2518` — сам конверт, `:2442`",
     "`src/ragraf/facade.py:618` — сам конверт, `:2518`"),
    ("docs/AGENTS-context.md",
     "`src/ragraf/facade.py:7247` — запись в `calibration`",
     "`src/ragraf/facade.py:7326` — запись в `calibration`"),
    ("docs/AGENTS-context.md", "`src/ragraf/mcp_server.py:2147`",
     "`src/ragraf/mcp_server.py:2174`"),
    ("docs/AGENTS-context.md", "`src/ragraf/cli.py:623`", "`src/ragraf/cli.py:619`"),
    ("docs/AGENTS-context.md", "`src/ragraf/facade.py:2271`",
     "`src/ragraf/facade.py:2347`"),
    ("AGENTS-TRAPS.md", "`src/ragraf/facade.py:2271`", "`src/ragraf/facade.py:2347`"),
    # AGENTS.md: диапазон схемы машинного ответа.
    ("AGENTS.md", "`src/ragraf/mcp_server.py:2130-2150`",
     "`src/ragraf/mcp_server.py:2157-2174`"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец {count} раз: {old[:70]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[-45:]} -> {new[-45:]}")
