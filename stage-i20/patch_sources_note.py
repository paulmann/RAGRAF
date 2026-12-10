# -*- coding: utf-8 -*-
"""Записка этапа И20 в `RELEASE-SOURCES.md` и одна фраза про голову сверки.

Две правки, обе — следствие публикации:
1. фраза «Таблица пересчитана после публикации 0.4.0» перестала быть верной:
   таблица пересчитана после публикации этапа И20, и голова названа в заголовке;
2. в блок изменений добавляется записка И20 — что объявлено и что исправлено.

Запуск: python stage-i20/patch_sources_note.py [--apply]
"""
from __future__ import annotations

import argparse
from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
BACKUP = Path(r"C:\AutoClaw\RAGRAF\.ragraf\backup-i20")

OLD_SENTENCE = ("Таблица пересчитана **после** публикации 0.4.0, и голова сверки названа "
                "в заголовке")
NEW_SENTENCE = ("Таблица пересчитана **после** публикации, и голова сверки названа "
                "в заголовке")

ANCHOR = ("описанием прошлого; поэтому порядок «сначала выпуск, потом таблица» и соблюдён.")

NOTE = """
> **Изменение 27.10.2026 (этап И20).** Переводы README объявлены: `community/README.ru.md`
> стал русской копией основного `README.md` — основной документ тоже на русском, и две
> разные русские редакции одного текста расходились молча, — а
> `community/README.{de,es,hi,zh}.md` объявлены **частичными переводами** с шапкой,
> которая называет недостающее содержание (раздел 1а). Тогда же исправлено то, чего не
> видно глазами: по 9 относительных ссылок в каждом переводе вели на `docs/ru/**` и
> `docs/DEFECTS.md`, которых в поставке нет; в блоках команд оставался русский
> заполнитель `-p <конфиг>`; числа поверхности 0.4.0 стояли рядом с картиной 0.3.x.
> Отправлено без тега: голова `e97ff8c`, это правка документов, а не выпуск версии.
> Таблица ниже пересчитана на этой голове.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    if "\r\n" in text:
        raise SystemExit("документ с CRLF — правка запрещена")

    updated = text
    if OLD_SENTENCE in updated:
        updated = updated.replace(OLD_SENTENCE, NEW_SENTENCE, 1)
        print("правка 1: фраза про голову сверки")
    else:
        print("правка 1: уже применена или фразы нет")

    if "Изменение 27.10.2026 (этап И20)" in updated:
        print("правка 2: записка И20 уже есть")
    else:
        if ANCHOR not in updated:
            raise SystemExit("не найден якорь для вставки записки И20")
        updated = updated.replace(ANCHOR, ANCHOR + "\n" + NOTE.strip("\n"), 1)
        print("правка 2: записка И20 добавлена")

    print(f"байт {len(text)} → {len(updated)}")
    if not args.apply or updated == text:
        print("файл не записан")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    (BACKUP / "RELEASE-SOURCES.md.bak-20261027-i20b").write_bytes(text.encode("utf-8"))
    DOC.write_bytes(updated.encode("utf-8"))
    print("записано")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
