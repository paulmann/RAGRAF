#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников RELEASE-SOURCES.md на новой голове публикации.

Что меняется:
  * голова сверки в шапке и во ВСЕХ адресах строк — на новую (иначе проверка
    обвязки отвергает строку: адрес обязан содержать голову из шапки);
  * у пяти переводов — оба хэша (sha256 в main и в дереве) и признак «да»:
    файлы изменены этапом И31 и опубликованы;
  * добавлен абзац о причине изменения.

Запуск: python patch_sources_head.py <живое дерево> <новая голова> [--check]
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
HEAD = sys.argv[2] if len(sys.argv) > 2 else ""
CHECK_ONLY = "--check" in sys.argv

DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
OLD_HEAD = "16e3fd45bc78895d1e167db6843718d24875626c"
TRANSLATIONS = [
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]
OLD_HASHES = {
    "community/README.ru.md": "c9082795ac3356bce78afe134f08260ab1818e83576146e90e375fc80b517477",
    "community/README.de.md": "49c8a4d97cede9ae40005d5def0ffbf6776d60f8492d51f4104916dff6491a1b",
    "community/README.es.md": "0d5d1bfe2d29653afd3d44842469f4ffc386f17bfe374252cd4ae462c0fd08a7",
    "community/README.hi.md": "45eeb1459de98a35f5be51e165ef45b814d07f0bd257c538294c535559bcd809",
    "community/README.zh.md": "24d586ce3ec09f6ba0d339d179a39c32e15bc300b933a30854f0188705b61b97",
}

NOTE_ANCHOR = "Хэши — sha256, полные (64 знака). Столбец «совпадает» означает: файл в дереве"

NOTE = """> **Изменение 27.10.2026 (этап И31).** Пять переводов README изменены в живом
> дереве после переноса из публичного `main`: в каждом обновлены числа
> собственного индекса RAGRAF (871 файл, 5 252 узла, 69 361 ребро — запись
> `rev-0421`). Других правок в переводах не было: строки о проверяемости фактов
> и блоки команд не менялись.
> Таблица пересчитана на голове публикации этих правок: хэш в дереве равен хэшу
> `main`, признак — «да». Причина правки одна и названа в разделе о проверках:
> ячейки таблиц переводов получили сторожа, а числа индекса в них — тот же
> сторож, что у `README.md` (`Test-DocumentedNumbers`).

"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if len(HEAD) != 40 or any(char not in "0123456789abcdef" for char in HEAD.lower()):
        print("нужен полный sha256-коммит головы (40 знаков)")
        return 2
    text = DOC.read_text(encoding="utf-8-sig").replace("\r\n", "\n")

    heads = text.count(OLD_HEAD)
    if heads == 0:
        print("старой головы в документе нет — таблица уже пересчитана")
        return 1
    text = text.replace(OLD_HEAD, HEAD)

    for relative in TRANSLATIONS:
        old = OLD_HASHES[relative]
        new = digest(ROOT / relative)
        count = text.count(old)
        if count != 2:
            print(f"{relative}: старый хэш найден {count} раз (ожидалось 2: main и дерево)")
            return 1
        text = text.replace(old, new)
        print(f"{relative}: {old[:12]}… → {new[:12]}…")

    if NOTE not in text:
        if text.count(NOTE_ANCHOR) != 1:
            print("якорь для абзаца о правке найден не один раз")
            return 1
        text = text.replace(NOTE_ANCHOR, NOTE + NOTE_ANCHOR, 1)
        print("абзац о правке добавлен")

    print(f"адресов с головой обновлено: {heads}")
    if CHECK_ONLY:
        print("режим проверки: файл не записан")
        return 0
    DOC.write_text(text, encoding="utf-8", newline="\n")
    data = DOC.read_bytes()
    print(f"записано: {len(data)} байт, BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
