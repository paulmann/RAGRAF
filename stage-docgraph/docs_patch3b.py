# -*- coding: utf-8 -*-
"""Числа поверхности в остальных документах: 62 → 64, 69 → 71.

Правится только там, где заявлено ДЕЙСТВУЮЩЕЕ число. Исторические замеры и
посторонние числа (71 с у индексации, 64 совпадения в примере статьи) не
трогаются: у них другое значение и другой смысл.

Заодно перечисляются два новых инструмента в INTEGRATION.md: там список назван
явно, и «69 инструментов» с прежним перечнем было бы расхождением.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_DOCS_ROOT") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

PAIRS = [
    ("docs/03_implementation/INTEGRATION.md",
     "Сервер объявляет **69 инструментов** с префиксом `ragraf_`",
     "Сервер объявляет **71 инструмент** с префиксом `ragraf_`"),
    ("docs/03_implementation/INTEGRATION.md",
     "и три инструмента контура качества (издание pro)",
     "и два инструмента документного графа (издание pro, возможность `doc-graph`): "
     "`entity_neighbors` (соседи сущности с адресом цитаты у каждого) и "
     "`doc_relations` (связи документов через общие сущности, адреса с обеих сторон) "
     "— и три инструмента контура качества (издание pro)"),
    ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
     "69 инструментов MCP, 62 операция фасада",
     "71 инструмент MCP, 64 операции фасада"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "все 24 подкоманды и 62 операции | 69 инструментов как операции",
     "все 24 подкоманды и 64 операции | 71 инструмент как операции"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "сервер отдаёт **69 инструментов**, фасад —",
     "сервер отдаёт **71 инструмент**, фасад —"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "62 операции, CLI — 24 подкоманды.",
     "64 операции, CLI — 24 подкоманды."),
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "сервер отдаёт **69 инструментов**,",
     "сервер отдаёт **71 инструмент**,"),
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "фасад — 62 операции, CLI — 24 подкоманды;",
     "фасад — 64 операции, CLI — 24 подкоманды;"),
    ("docs/05_article/RAGRAF_ARTICLE.md",
     'subgraph FACADE["Фасад: 62 операции"]',
     'subgraph FACADE["Фасад: 64 операции"]'),
]


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    cache: dict[Path, str] = {}
    for relative, old, new in PAIRS:
        path = LIVE / relative
        text = cache.get(path) or path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{relative}: «{old[:60]}» встречается {count} раз(а)")
        cache[path] = text.replace(old, new, 1)
        print(f"  {relative}: {old[:52]} → {new[:52]}")
    for path, text in cache.items():
        shutil.copy2(path, BACKUP / path.name)
        path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
