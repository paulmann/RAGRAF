# -*- coding: utf-8 -*-
"""Документы, которые обязаны назвать новую возможность и её число.

Чекер измеряет три вещи, и каждая — отдельный факт:

  * `docs/03_implementation/EDITIONS-PRO.md` — таблица возможностей по изданиям и
    итоговые числа (Pro 12, Enterprise 16);
  * `tests/test_offline_attest.py` — замер «у enterprise ровно N возможностей»;
  * `community/EULA.md` — перечень платных возможностей уровня Pro.

Правка идёт точными заменами: каждая проверяется на «ровно одно вхождение».
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

ROW = ("| `doc-graph` | pro | `shipped` | `src/ragraf/docgraph_extract.py`, "
       "`src/ragraf/docgraph_ops.py`: проход извлечения фактов из документов через "
       "LLM и две операции чтения — `entity_neighbors` (соседи сущности, `depth` "
       "1..3) и `doc_relations` (связи документов через общие сущности). У каждого "
       "факта в ответе адрес `path:line`, у пары документов — адреса с обеих сторон; "
       "факт без адреса отбрасывается и считается в `rejected_no_citation`. Гейт "
       "закрывает и чтение, и запуск прохода (`docgraph build`, `index --doc-graph`). "
       "Проверки: `tests/test_docgraph_ops.py` (63 свойства), "
       "`tests/test_docgraph_extract.py` (31), "
       "`tests/test_docgraph_foundation.py` (72) | — |")

PAIRS: list[tuple[str, str, str]] = [
    # таблица возможностей: строка встаёт сразу после doc-ocr (родственные)
    ("docs/03_implementation/EDITIONS-PRO.md",
     "| `quality-loop` | pro |",
     ROW + "\n| `quality-loop` | pro |"),
    # итоговые числа
    ("docs/03_implementation/EDITIONS-PRO.md",
     "Итог по изданиям: у **enterprise** действуют **15 возможностей** (шесть базовых",
     "Итог по изданиям: у **enterprise** действуют **16 возможностей** (шесть базовых"),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "Community + `quality-loop` + `shared-index` + `secret-broker` + "
     "`exclude-management` + `doc-ocr` + четыре enterprise).",
     "Community + `quality-loop` + `shared-index` + `secret-broker` + "
     "`exclude-management` + `doc-ocr` + `doc-graph` + четыре enterprise)."),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "`secret-broker` + `exclude-management` + `doc-ocr`), в `missing` — четыре enterprise.",
     "`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph`), "
     "в `missing` — четыре enterprise."),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "# 78 свойств, enterprise = 12 возможностей",
     "# 79 свойств, enterprise = 16 возможностей"),
    # замер в проверке офлайн-лицензии
    ("tests/test_offline_attest.py",
     'check(len(env_payload.get("features") or []) == 15,',
     'check(len(env_payload.get("features") or []) == 16,'),
    ("tests/test_offline_attest.py",
     '"у enterprise пятнадцать возможностей (шесть базовых и девять платных)"',
     '"у enterprise шестнадцать возможностей (шесть базовых и десять платных)"'),
    ("tests/test_offline_attest.py",
     "            # `doc-ocr` (OCR, издание pro). Число берётся замером, а не по\n"
     "            # памяти о прежнем этапе.",
     "            # `doc-ocr` (OCR, издание pro). 01.11.2026 — четырнадцатая\n"
     "            # (`doc-graph`: документный граф, операции `entity_neighbors` и\n"
     "            # `doc_relations`). Число берётся замером, а не по памяти о\n"
     "            # прежнем этапе."),
    # EULA: перечень уровня Pro
    ("community/EULA.md",
     "- `doc-ocr` — распознавание текста на изображениях и сканах локальным движком",
     "- `doc-graph` — документный граф: извлечение фактов из документов через модель "
     "и две операции чтения (`entity_neighbors`, `doc_relations`) с адресом у каждого "
     "факта; на Community обе операции отвечают отказом с названием издания.\n"
     "- `doc-ocr` — распознавание текста на изображениях и сканах локальным движком"),
]


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    cache: dict[Path, str] = {}
    for relative, old, new in PAIRS:
        path = LIVE / relative
        text = cache.get(path) or path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{relative}: «{old[:60]}» — вхождений {count}")
        cache[path] = text.replace(old, new, 1)
        print(f"  {relative}: {old[:56]}")
    for path, text in cache.items():
        shutil.copy2(path, BACKUP / path.name)
        path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
