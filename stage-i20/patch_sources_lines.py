# -*- coding: utf-8 -*-
"""Две строки `RELEASE-SOURCES.md` §5: убрать ссылки «файл:строка» на прежнюю редакцию.

Измеренный дефект (этап И20): таблица §5 называла `community/README.ru.md:429` и
`:431` — там жил текст о прежней лицензии. С этапа И20 файл стал зеркалом
`README.md` (410 строк), и обе ссылки стали «вне диапазона»: проверка
`tools/check_line_refs.py` (268 наблюдений) падала на них, и вместе с ней падала
28-я проверка чекера.

Ссылка не восстанавливается: текста по этим строкам больше нет. Строка таблицы
называет файл и этап, а номер строки не повторяет — иначе документ снова укажет
в пустоту при следующей правке файла.

Запуск: python stage-i20/patch_sources_lines.py [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
BACKUP = Path(r"C:\AutoClaw\RAGRAF\.ragraf\backup-i20")

EDITS = [
    (
        "| `community/README.ru.md:429` | «PolyForm Noncommercial 1.0.0»",
        "| `community/README.ru.md` (этап 3; номера строк не повторяются: с этапа И20 "
        "файл — зеркало `README.md`) | «PolyForm Noncommercial 1.0.0»",
    ),
    (
        "| `community/README.ru.md:431` | «значок показывает Other",
        "| `community/README.ru.md` (этап 3, та же причина) | «значок показывает Other",
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    if "\r\n" in text:
        raise SystemExit("документ с CRLF — правка запрещена")

    updated = text
    applied = 0
    for old, new in EDITS:
        count = updated.count(old)
        if count == 0:
            print(f"уже применено: {old[:50]!r}")
            continue
        if count != 1:
            raise SystemExit(f"ожидалось одно вхождение, найдено {count}: {old[:60]!r}")
        updated = updated.replace(old, new)
        applied += 1

    print(f"RELEASE-SOURCES.md: правок {applied}, байт {len(text)} → {len(updated)}")
    if not args.apply or updated == text:
        print("файл не записан" if not args.apply else "изменений нет")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "RELEASE-SOURCES.md.bak-20261027-i20").write_bytes(text.encode("utf-8"))
    DOC.write_bytes(updated.encode("utf-8"))
    print("записано")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
