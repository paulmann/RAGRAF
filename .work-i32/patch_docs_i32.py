#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правки документов этапа И32: гигиена BOM/CRLF и абзац в RELEASE-SOURCES.

1. tools/check_bom_crlf.py — два новых файла в список штатной очистки.
2. docs/03_implementation/RELEASE-SOURCES.md — абзац о новой 40-й проверке и о
   том, чего она НЕ проверяет; голова публикации и хэши подставляются позже
   (patch_sources_i32.py), потому что до публикации их не существует.

Запуск: python patch_docs_i32.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv

HYGIENE_OLD = """    "docs/03_implementation/tables.json",
    "tools/check_table_rows.py",
]"""

HYGIENE_NEW = """    "docs/03_implementation/tables.json",
    "tools/check_table_rows.py",
    # Пункты списков (этап И32, 27.10.2026): объявление правила разбора, видов
    # пунктов, перечня списков и якорей по языку плюс сама проверка. Причина та же
    # и измерена четырежды: файл, которого нет в этом списке, гигиеной не
    # осматривается, и проверка о нём молчит.
    "docs/03_implementation/lists.json",
    "tools/check_list_items.py",
]"""

SOURCES_ANCHOR = ("Хэши — sha256, полные (64 знака). Столбец «совпадает» означает: файл в дереве")

SOURCES_NOTE = """> **Изменение 27.10.2026 (этап И32).** Пять переводов README изменены в живом
> дереве после переноса из публичного `main`: в каждом обновлены числа
> собственного индекса RAGRAF (запись `rev-????`). Других правок в переводах не
> было: пункты списков во всех пяти сошлись с `README.md` по позициям и
> защищённой части при первом же прогоне новой проверки.
> Таблица пересчитана на голове публикации этих правок: хэш в дереве равен хэшу
> `main`, признак — «да».

> **Что проверяет новая 40-я проверка и чего она НЕ проверяет.** Пункты списков
> перевода сверяются с `README.md` ПОЗИЦИЯМИ: вид и номер маркера, отступ,
> обрамлённый код (точно и по порядку), адреса ссылок, числа (значением и набором
> с учётом кратности) и число разделителей `<br>`. Замер 27.10.2026: списков 4 и
> пунктов 22 в каждом из шести файлов (11 + 3 + 3 + 5), всего 132 пункта;
> расхождений защищённой части — 0 во всех пяти переводах. Правило разбора, виды
> пунктов, перечень списков и якоря оглавления по языку объявлены ДАННЫМИ —
> `docs/03_implementation/lists.json`, — а не словарём в коде: строгость меняется
> правкой данных.
> НЕ проверяется: смысл и правильность пункта (перевод, неверно пересказавший
> пункт, пройдёт зелёным); отрисовка списка GitHub — ширина отступа, «плотный» и
> «свободный» список не воспроизводятся; куда ведёт якорь оглавления —
> существует ли названный им заголовок, — это следующий слой, названный в отчёте
> этапа; признак «да/нет» внутри пункта (в списках README его нет — замер: 0).

"""


def main() -> int:
    hygiene_path = ROOT / "tools/check_bom_crlf.py"
    hygiene = hygiene_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if "tools/check_list_items.py" in hygiene:
        print("гигиена: файлы уже записаны — правка не нужна")
    else:
        if hygiene.count(HYGIENE_OLD) != 1:
            raise SystemExit("гигиена: якорь списка найден не один раз")
        hygiene = hygiene.replace(HYGIENE_OLD, HYGIENE_NEW, 1)
        print("гигиена: два файла добавлены")

    sources_path = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
    sources = sources_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if "этап И32" in sources:
        print("источники: абзац этапа уже есть — правка не нужна")
    else:
        if sources.count(SOURCES_ANCHOR) != 1:
            raise SystemExit("источники: якорь для абзаца найден не один раз")
        sources = sources.replace(SOURCES_ANCHOR, SOURCES_NOTE + SOURCES_ANCHOR, 1)
        print("источники: абзац этапа добавлен")

    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0
    for path, text in ((hygiene_path, hygiene), (sources_path, sources)):
        path.write_text(text, encoding="utf-8", newline="\n")
        data = path.read_bytes()
        print(f"записано: {path} — {len(data)} байт, "
              f"BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
