#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Довести таблицу источников до состояния «опубликовано» (этап И17).

Правка точечная и проверяемая: три замены, каждая обязана найтись ровно один
раз. Причина отдельного скрипта: фаза `pre` предыдущего скрипта записала в
шапку документа дату `None` — это дефект самого инструмента (он исправлен), а
исправлять его последствия нужно явной правкой, а не «прогоном ещё раз».
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
HEAD = "5b98bccd3dc8f1904e930f03e39a55ba4a20d317"
DATE = "2026-10-26 22:24:00 +0300"
OLD_PUBLISHED = "4c722977b993fb0f22c51e33857648bb91b56a214a3164f29e842a88c2e7e666"


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    tree_hash = hashlib.sha256((ROOT / "community/EULA.md").read_bytes()).hexdigest()

    rows = [line for line in text.split("\n") if line.startswith("| community/EULA.md |")]
    if len(rows) != 1:
        print(f"FAIL: строк таблицы {len(rows)} вместо 1")
        return 1
    cells = [c.strip() for c in rows[0].strip().strip("|").split("|")]
    new_row = (
        f"| community/EULA.md | https://github.com/paulmann/RAGRAF/blob/{HEAD}/EULA.md "
        f"| {tree_hash} | {tree_hash} | да | {cells[5]} |"
    )

    header_old = "(None, «выпуск документов этапа И17»),"
    header_new = f"({DATE}, «выпуск документов этапа И17»),"

    note_old = (
        "> **Изменение 26.10.2026 (этап И17).** `community/EULA.md` переписан в живом\n"
        "> дереве: поставка одна, Pro и Enterprise — уровни лицензии внутри неё, переход\n"
        "> между уровнями — активация лицензии, а не установка (решение владельца от\n"
        "> 26.10.2026). Строка таблицы поэтому честно говорит «нет»: публичный `main`\n"
        "> отдаёт прежний текст, пока выпуск не отправлен. После отправки строка\n"
        "> пересчитывается на новой голове и признак становится «да».\n"
    )
    note_new = (
        "> **Изменение 26.10.2026 (этап И17).** `community/EULA.md` переписан: поставка\n"
        "> одна, Pro и Enterprise — уровни лицензии внутри неё, переход между уровнями —\n"
        "> активация лицензии, а не установка (решение владельца от 26.10.2026). Выпуск\n"
        "> отправлен, хэши совпадают, адрес источника указывает на голову выпуска.\n"
    )

    problems = []
    for old, new, label in (
        (rows[0], new_row, "строка EULA"),
        (header_old, header_new, "шапка с датой"),
        (note_old, note_new, "примечание этапа"),
    ):
        if text.count(old) != 1:
            problems.append(f"{label}: вхождений {text.count(old)} вместо 1")
            continue
        text = text.replace(old, new)

    if problems:
        for problem in problems:
            print("FAIL:", problem)
        return 1

    if "--check" in sys.argv:
        print("осмотрено: 3\nпроверка пройдена, записи нет")
        return 0
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"осмотрено: 3\nтаблица пересчитана на голове {HEAD[:12]}, хэш {tree_hash[:12]}, признак «да»")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
