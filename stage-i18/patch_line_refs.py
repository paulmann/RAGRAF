# -*- coding: utf-8 -*-
"""Ссылки «файл:строка» в документах: сдвиг после вставок этапа И18.

Вставки в `src/ragraf/edition.py` (+33 строки: проверка раздела roadmap) и в
`src/ragraf/mcp_server.py` (+95 строк: описания, пометки и обработчики двух
инструментов брокера) сдвинули строки, на которые ссылаются AGENTS.md и
docs/AGENTS-context.md. Ссылка, ведущая в другое место, — не опечатка: по ней
проверяют утверждение, и она молча врёт.

Замер после правки (grep по маркеру):
  edition.py: `missing.append` — 764 и 787, `features_available.append` — 795
  mcp_server.py: `structuredContent` — 1653, `_OUTPUT_SCHEMA` — 1670,
                 `ragraf-check` / `ragraf-repair` — 2403 и 2418
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

AGENTS = ROOT / "AGENTS.md"
CONTEXT = ROOT / "docs" / "AGENTS-context.md"

PATCHES: list[tuple[pathlib.Path, list[tuple[str, str, str]]]] = [
    (AGENTS, [
        ("(`src/ragraf/mcp_server.py`, 59 инструментов с префиксом `ragraf_`)",
         "(`src/ragraf/mcp_server.py`, 61 инструмент с префиксом `ragraf_`)",
         "число инструментов"),
        ("(`src/ragraf/mcp_server.py:2326-2410`)",
         "(`src/ragraf/mcp_server.py:2397-2420`)",
         "строки подсказок"),
        ("(`src/ragraf/mcp_server.py:1582-1595`)",
         "(`src/ragraf/mcp_server.py:1653-1670`)",
         "строки structuredContent"),
        ("(`src/ragraf/edition.py:713-775`)",
         "(`src/ragraf/edition.py:760-800`)",
         "строки правила features"),
    ]),
    (CONTEXT, [
        ("(`src/ragraf/edition.py:733`)",
         "(`src/ragraf/edition.py:764`)",
         "строки раздела missing"),
        ("(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:1599`)",
         "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:1670`)",
         "строки схемы ответа"),
    ]),
]


def main() -> int:
    for path, pairs in PATCHES:
        text = path.read_text(encoding="utf-8", newline="")
        for old, new, label in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОШИБКА: {path.name}: {label}: фрагмент встречается {count} раз")
                return 2
            text = text.replace(old, new, 1)
            print(f"правка: {path.name}: {label}")
        path.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
