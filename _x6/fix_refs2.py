"""Ссылки X6 по замеру: точные адреса, каждый сверен с содержимым файла.

Номера получены замером после правок X6, а не сдвигом «на сколько-то»:
у каждого адреса проверяется, что по нему лежит именно тот объект, который
называет утверждение.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    # --- AGENTS.md: ресурсы, подсказки, structuredContent -------------------
    ("AGENTS.md",
     "`ragraf://corpus/{name}/map` — `src/ragraf/mcp_server.py:2785-2833`), подсказки",
     "`ragraf://corpus/{name}/map` — `src/ragraf/mcp_server.py:2862-2910`), подсказки"),
    ("AGENTS.md",
     "`ragraf-check` / `ragraf-repair` (`src/ragraf/mcp_server.py:2945-2990`) и",
     "`ragraf-check` / `ragraf-repair` (`src/ragraf/mcp_server.py:3022-3067`) и"),
    ("AGENTS.md",
     "машинная копия ответа `structuredContent` (`src/ragraf/mcp_server.py:2157-2174`);",
     "машинная копия ответа `structuredContent` (`src/ragraf/mcp_server.py:2207-2224`);"),
    # --- docs/AGENTS-context.md -------------------------------------------
    ("docs/AGENTS-context.md",
     "(`src/ragraf/facade.py:2619` — сам конверт, `:2518` — единая точка сборки; контракт",
     "(`src/ragraf/facade.py:618` — сам конверт, `:2619` — единая точка сборки; контракт"),
    ("docs/AGENTS-context.md",
     "калибровки (`src/ragraf/facade.py:7326` — запись в `calibration`, `:7025` — фиксация). Обманывать это ожидание — регресс",
     "калибровки (`src/ragraf/facade.py:7427` — запись в `calibration`, `:7416` — фиксация). Обманывать это ожидание — регресс"),
    ("docs/AGENTS-context.md",
     "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2174`). Проверено разведкой по коду",
     "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:2224`). Проверено разведкой по коду"),
    ("docs/AGENTS-context.md",
     "(`src/ragraf/cli.py:33`, `:603-623`).",
     "(`src/ragraf/cli.py:33`, `:632-652`)."),
    ("docs/AGENTS-context.md",
     "реестра (`tools/check_all.py:347`), а наборы, работающие с собственным конфигом",
     "реестра (`tools/check_all.py:348`), а наборы, работающие с собственным конфигом"),
    ("docs/AGENTS-context.md",
     "операцией гоняет сторожа (`src/ragraf/facade.py:2347`). Сторож видел в копии",
     "операцией гоняет сторожа (`src/ragraf/facade.py:2448`). Сторож видел в копии"),
    # --- docs/03_implementation/QUALITY-CASES.md --------------------------
    ("docs/03_implementation/QUALITY-CASES.md",
     "(`usage_call`,\n`src/ragraf/telemetry.py:283`). Обход",
     "(`usage_call`,\n`src/ragraf/telemetry.py:287`). Обход"),
    # --- AGENTS-TRAPS.md --------------------------------------------------
    ("AGENTS-TRAPS.md",
     "поднимают фасад, а он перед каждой операцией гоняет сторожа\n        (`src/ragraf/facade.py:2347`);",
     "поднимают фасад, а он перед каждой операцией гоняет сторожа\n        (`src/ragraf/facade.py:2448`);"),
    # --- tools/check_line_refs.py: якорь пары содержал сам адрес ----------
    ("tools/check_line_refs.py",
     'anchor="прогон проверок (`tools/check_all.py:384`)"',
     'anchor="прогон проверок (`tools/check_all.py:385`)"'),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {rel}: образцов {count}: {old[:70]!r}")
        continue
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: исправлено")
