# -*- coding: utf-8 -*-
"""Дочинить четыре ссылки AGENTS.md, где на одной строке несколько адресов.

Автоправка от признака тут не годится: три ссылки стоят в одной строке, и замена
«последней подходящей» каскадом переставила их между утверждениями. Поэтому
адреса назначаются по СМЫСЛУ утверждения, а проверка после — `check_line_refs`.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

PAIRS = [
    # ресурсы: `_resources_list` (STATUS_URI, CATALOG_URI, шаблон map)
    ("`ragraf://corpus/{name}/map` — `src/ragraf/mcp_server.py:1927-1964`",
     "`ragraf://corpus/{name}/map` — `src/ragraf/mcp_server.py:2530-2590`"),
    # готовые запросы: `_prompts_list`
    ("(`src/ragraf/mcp_server.py:2628-2654`)",
     "(`src/ragraf/mcp_server.py:2690-2730`)"),
    # схема машинного ответа
    ("(`src/ragraf/mcp_server.py:1864-1884`)",
     "(`src/ragraf/mcp_server.py:1927-1964`)"),
    # индексатор: единственный вызов corpus.scan
    ("`src/ragraf/indexer.py:801`", "`src/ragraf/indexer.py:812`"),
    # сторож: вызов там же, строка 200 (первое упоминание — текст описания)
    ("`src/ragraf/watch.py:812`", "`src/ragraf/watch.py:200`"),
]


def main() -> int:
    path = LIVE / "AGENTS.md"
    original = path.read_text(encoding="utf-8")
    text = original
    for old, new in PAIRS:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"вхождений {count} (нужно одно): {old[:70]}")
        text = text.replace(old, new, 1)
        print(f"  {old[:60]} → {new[:60]}")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / "AGENTS.md")
    path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
