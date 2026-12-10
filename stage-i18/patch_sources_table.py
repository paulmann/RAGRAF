# -*- coding: utf-8 -*-
"""Таблица источников: EULA изменён этапом И18 и ещё не опубликован.

Строка `community/EULA.md` обязана называть ФАКТИЧЕСКИЙ хэш файла в дереве, а
признак «совпадает с публичным main» — не врать. Изменение не опубликовано
(публикация — отдельное решение владельца), поэтому: хэш в таблице = новый,
хэш публикации остаётся прежним, признак = «нет», рядом названа причина.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "docs" / "03_implementation" / "RELEASE-SOURCES.md"

ROW_OLD = (
    "| community/EULA.md | https://github.com/paulmann/RAGRAF/blob/"
    "5b98bccd3dc8f1904e930f03e39a55ba4a20d317/EULA.md | "
    "1ea1866c28f181bf9135732b1a2e6806eec22b6b6ff66603b9a25b347767b22a | "
    "1ea1866c28f181bf9135732b1a2e6806eec22b6b6ff66603b9a25b347767b22a | да | EULA.md |\n"
)

ROW_NEW = (
    "| community/EULA.md | https://github.com/paulmann/RAGRAF/blob/"
    "5b98bccd3dc8f1904e930f03e39a55ba4a20d317/EULA.md | "
    "1ea1866c28f181bf9135732b1a2e6806eec22b6b6ff66603b9a25b347767b22a | "
    "de3a473f73d39dedb64f362384554f25584979d62b51f8ea50c5d531bab75a3a | нет | EULA.md |\n"
)

NOTE_ANCHOR = (
    "> **Изменение 26.10.2026 (этап И17).** `community/EULA.md` переписан: поставка\n"
    "> одна, Pro и Enterprise — уровни лицензии внутри неё, переход между уровнями —\n"
    "> активация лицензии, а не установка (решение владельца от 26.10.2026). Выпуск\n"
    "> отправлен, хэши совпадают, адрес источника указывает на голову выпуска.\n"
)

NOTE_ADD = (
    NOTE_ANCHOR
    + "\n"
    + "> **Изменение 26.10.2026 (этап И18).** В `community/EULA.md` добавлен уровень\n"
    "> Pro — `secret-broker` переведён в предмет (код есть и проверен), а `connectors`\n"
    "> и `fleet` сняты из предмета всех уровней и названы в плане развития. Выпуск НЕ\n"
    "> отправлялся: публикация — отдельное решение владельца, поэтому строка выше\n"
    "> честно говорит «не совпадает с main», а хэш публикации остался прежним.\n"
    "> После публикации строка пересчитывается на новой голове — это правило раздела,\n"
    "> а не пожелание.\n"
)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "этап И18" in text:
        print("правка уже есть")
        return 0
    for old, new, label in ((ROW_OLD, ROW_NEW, "строка EULA"),
                            (NOTE_ANCHOR, NOTE_ADD, "примечание о непубликации")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
