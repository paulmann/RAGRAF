# -*- coding: utf-8 -*-
"""Этап 3.1, часть 1: числа в текстах навыка.

Замер: `docs/skills/ragraf-core/reference/operations.md:8-9` заявляет «39 операций /
41 инструмент» при фактических 64 и 71; `SKILL.md:102-103` — то же; `reference/
repair.md:201` — «33 проверки» при 45. Ни одно из этих чисел не сверялось ничем:
`check_skill_variants.py` применял правило чисел только к КОПИЯМ файлов с режимом
`declared`, а `operations.md` и `repair.md` объявлены `identical` — то есть
проверялось лишь побайтовое совпадение копий, а совпадать они могли и в неверном.

Правится текст (здесь) и механизм (следующий скрипт). Одно без другого
бесполезно: числа без проверки снова уедут, проверка без чисел сразу красная.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"

OPS = "docs/skills/ragraf-core/reference/operations.md"
SKILL = "docs/skills/ragraf-core/SKILL.md"
REPAIR = "docs/skills/ragraf-core/reference/repair.md"

PAIRS: list[tuple[str, str, str]] = [
    # --- operations.md: действующие числа ---
    (OPS,
     "Фасад объявляет 39 операций вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
     "инструментов агента — 41 инструмент с префиксом `ragraf_`",
     "Фасад объявляет **64 операции** вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
     "инструментов агента — **71 инструмент** с префиксом `ragraf_`"),
    # --- operations.md: что показывает документный слой и документный граф ---
    (OPS,
     "| Что в таблице | `schema` |",
     "| Что в документе и где именно | `doc_search`, `doc_get` | адрес чанка "
     "(`path:12`, `path#anchor`, `path:page=3`, `path:sheet=Лист!A1:B2`), структура "
     "узла и провенанс разбора; сначала индекс, затем диск с названным источником | "
     "смысл текста: это адрес и текст, а не вывод |\n"
     "| Разобран ли документ | `doc_status`, `doc_validate` | состояние извлечения, "
     "частичные чанки, нарушения чанкинга | качество содержания документа |\n"
     "| Кто рядом с сущностью в документах | `entity_neighbors` (издание pro) | соседи "
     "с видом связи, весом и адресом цитаты у КАЖДОГО; `depth` 1..3, вид "
     "`entity`/`theme` | связи, которых нет в слое: сущности извлекает модель |\n"
     "| Какие документы связаны | `doc_relations` (издание pro) | пары документов через "
     "общие сущности с адресами упоминания с ОБЕИХ сторон | намерение автора: это "
     "общие имена, а не ссылка |\n"
     "| Что в таблице | `schema` |"),
    # --- operations.md: перечень «чего нет» устарел (OCR и документный граф есть) ---
    (OPS,
     "- Документы (PDF/DOCX/XLSX/PPTX/EML/ODT/RTF) читаются извлекателем; `path:line`\n"
     "  для них — строка извлечённого текста с маркером страницы/листа/слайда. OCR нет;\n"
     "  `.msg` без библиотеки `extract-msg` даёт `unavailable`, а не текст.",
     "- Документы (PDF/DOCX/XLSX/PPTX/EML/ODT/RTF) читаются извлекателем; `path:line`\n"
     "  для них — строка извлечённого текста с маркером страницы/листа/слайда. OCR есть\n"
     "  только в издании pro (`doc_ocr`, локальный движок): на Community операция\n"
     "  отвечает отказом с названием издания, а не притворяется, что распознавания нет.\n"
     "  `.msg` без библиотеки `extract-msg` даёт `unavailable`, а не текст.\n"
     "- Документного графа нет на Community: `entity_neighbors` и `doc_relations`\n"
     "  объявлены возможностью `doc-graph` (издание pro) вместе с проходом извлечения."),
    # --- repair.md: baseline чекера ---
    (REPAIR,
     "записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 33 проверки**.",
     "записан в `AGENTS.md`, раздел 10 — **0 ошибок, 0 предупреждений, 45 проверок**."),
    # --- SKILL.md: действующие числа (историю не трогаем) ---
    (SKILL,
     "   называли 18, 16 и 21. С 19 октября 2026 действующие числа — **41 инструмент\n"
     "   и 39 операций** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`); из них\n"
     "   новые — `route` (маршрут к локальному индексу) и `feedback`/`analytics`\n"
     "   (локальные отчёты).",
     "   называли 18, 16 и 21. Действующие числа на 01.11.2026 — **71 инструмент\n"
     "   и 64 операции** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к\n"
     "   прежним добавились документный слой (`doc_*`), документный граф\n"
     "   (`entity_neighbors`, `doc_relations`) и внешний доступ."),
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
        print(f"  {relative}: правка {len(old)} → {len(new)} символов")
    for path, text in cache.items():
        shutil.copy2(path, BACKUP / path.name)
        path.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
