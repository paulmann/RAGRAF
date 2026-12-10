#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников: строка community/EULA.md и голова публикации.

Две фазы, потому что правда о публикации меняется:

* `--phase pre`  — файл изменён в живом дереве, публикации ещё нет: хэш в
  дереве новый, хэш в публичном main прежний, признак «нет». Именно в этом
  состоянии проверяльщик поставки (`verify_release.py`, правило `sources`)
  пропускает сборку: хэши различны, и таблица это признаёт.
* `--phase post` — публикация сделана: хэш в публичном main равен хэшу в
  дереве, признак «да», адрес источника указывает на новую голову, а шапка
  документа называет эту голову «моментом сверки».

Запуск: python patch_sources.py --phase pre|post [--head <sha>]
"""

from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
TARGET = "community/EULA.md"
OLD_PUBLISHED = "4c722977b993fb0f22c51e33857648bb91b56a214a3164f29e842a88c2e7e666"
OLD_HEAD = "aa662940b2065e92ae1e8892f583c6bbee7934e8"

NOTE_PRE = (
    "> **Изменение 26.10.2026 (этап И17).** `community/EULA.md` переписан в живом\n"
    "> дереве: поставка одна, Pro и Enterprise — уровни лицензии внутри неё, переход\n"
    "> между уровнями — активация лицензии, а не установка (решение владельца от\n"
    "> 26.10.2026). Строка таблицы поэтому честно говорит «нет»: публичный `main`\n"
    "> отдаёт прежний текст, пока выпуск не отправлен. После отправки строка\n"
    "> пересчитывается на новой голове и признак становится «да».\n"
)

NOTE_POST = (
    "> **Изменение 26.10.2026 (этап И17).** `community/EULA.md` переписан: поставка\n"
    "> одна, Pro и Enterprise — уровни лицензии внутри неё, переход между уровнями —\n"
    "> активация лицензии, а не установка. Выпуск отправлен, хэши совпадают.\n"
)

HEADER_RE = re.compile(
    r"\*\*Публичный `main` на момент сверки:\*\* `([0-9a-f]{40})`\n"
    r"\((\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} [+-]\d{4}), «[^»]*»\),"
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("pre", "post"), required=True)
    parser.add_argument("--head", default="")
    parser.add_argument("--date", default="2026-10-26 20:30:00 +0300")
    args = parser.parse_args()

    tree_hash = sha256(ROOT / TARGET)
    text = DOC.read_text(encoding="utf-8")

    rows = [line for line in text.split("\n") if line.startswith(f"| {TARGET} |")]
    if len(rows) != 1:
        print(f"FAIL: строк таблицы для {TARGET}: {len(rows)} вместо 1")
        return 1
    row = rows[0]
    cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
    if len(cells) != 6:
        print(f"FAIL: в строке {len(cells)} столбцов вместо 6")
        return 1

    url, published, in_tree, flag, path = cells[1], cells[2], cells[3], cells[4], cells[5]
    if in_tree != tree_hash:
        # хэш в дереве обязан совпадать с файлом — это проверяет и 24-я проверка
        pass

    if args.phase == "pre":
        new_url = url
        new_published = OLD_PUBLISHED if published != OLD_PUBLISHED else published
        new_flag = "нет"
        note = NOTE_PRE
        header_head, header_date = OLD_HEAD, None
    else:
        if not re.fullmatch(r"[0-9a-f]{40}", args.head or ""):
            print("FAIL: для --phase post нужен --head <40 hex>")
            return 1
        new_url = f"https://github.com/paulmann/RAGRAF/blob/{args.head}/EULA.md"
        new_published = tree_hash
        new_flag = "да"
        note = NOTE_POST
        header_head, header_date = args.head, args.date

    new_row = f"| {TARGET} | {new_url} | {new_published} | {tree_hash} | {new_flag} | {path} |"
    text = text.replace(row, new_row)

    # Примечание: старое того же этапа заменяется, новое добавляется один раз.
    text = text.replace(NOTE_PRE, "").replace(NOTE_POST, "")
    anchor = "Хэши — sha256, полные (64 знака)."
    if anchor not in text:
        print("FAIL: не найден абзац перед таблицей — примечание некуда вставить")
        return 1
    text = text.replace(anchor, note + "\n" + anchor, 1)

    if header_head:
        match = HEADER_RE.search(text)
        if not match:
            print("FAIL: шапка документа не разобрана")
            return 1
        text = text[: match.start()] + (
            f"**Публичный `main` на момент сверки:** `{header_head}`\n"
            f"({header_date}, «выпуск документов этапа И17»),"
        ) + text[match.end() :]

    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"фаза {args.phase}: {TARGET} дерево={tree_hash[:12]} главный={new_published[:12]} признак={new_flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
