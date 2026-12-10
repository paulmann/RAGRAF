"""Починить ссылки `файл:строка`, сдвинувшиеся от вставок этапа 9.

Каждая правка — точная пара «было → стало» с проверкой числа вхождений. Номера
не выдуманы: они найдены поиском по признаку (`corpus.scan(`, `_OUTPUT_SCHEMA`,
`cpg_downgrade`, `INSERT INTO calibration`, `def save(`, `"secrets",`) в целевом
файле этой же сессии.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = {
    "AGENTS.md": [
        ("`src/ragraf/indexer.py:609`", "`src/ragraf/indexer.py:630`", 1),
        ("`src/ragraf/mcp_server.py:2525-2548`", "`src/ragraf/mcp_server.py:2570-2600`", 1),
        ("`src/ragraf/mcp_server.py:1779-1796`", "`src/ragraf/mcp_server.py:1810-1830`", 1),
    ],
    "docs/AGENTS-context.md": [
        ("`src/ragraf/facade.py:5606`", "`src/ragraf/facade.py:5735`", 1),
        ("`:5609` — фиксация", "`:5739` — фиксация", 1),
        ("`src/ragraf/mcp_server.py:1796`", "`src/ragraf/mcp_server.py:1827`", 1),
        ("`src/ragraf/indexer.py:1462-1477`", "`src/ragraf/indexer.py:1485-1500`", 1),
        ("`:1467`)", "`:1492`)", 1),
        ("`src/ragraf/cli.py:2180-2260`", "`src/ragraf/cli.py:2223-2439`", 1),
        ("`src/ragraf/settings.py:505`", "`src/ragraf/settings.py:550`", 2),
    ],
}


def main() -> int:
    problems: list[str] = []
    for rel, edits in EDITS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for old, new, expected in edits:
            count = text.count(old)
            if count != expected:
                problems.append(f"{rel}: {old!r} — вхождений {count}, ожидалось {expected}")
                continue
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"обновлён {rel}")
    for problem in problems:
        print(f"СТОП: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
