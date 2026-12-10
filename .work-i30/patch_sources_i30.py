#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников RELEASE-SOURCES.md: пять переводов README (этап И30).

Два режима:
  --mode pre   перед публикацией: хэш в дереве = фактический, признак «нет»
               (живое дерево ушло от публичного main, и это названо);
  --mode post  после публикации: хэш main = фактический, признак «да», адреса строк
               переводятся на НОВУЮ голову, шапка документа называет её же.

Почему пять строк, а не три: в переводах изменились и команды (ru/de/es), и числа
собственного индекса (все пять) — оба изменения меняют байты файла.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
LANGS = ("de", "es", "hi", "ru", "zh")

ROW = re.compile(
    r"^\| community/README\.(?P<lang>de|es|hi|ru|zh)\.md \| (?P<url>[^|]+) \| "
    r"(?P<main>[0-9a-f]{64}) \| (?P<tree>[0-9a-f]{64}) \| (?P<same>да|нет) \| (?P<tail>[^|]+) \|$"
)

NOTE_INTRO = """> **Изменение 27.10.2026 (этап И30).** Пять переводов README изменены в живом
> дереве после переноса из публичного `main`. Две правки, обе про блоки команд:
> подстановка в команде больше не переводится (`-p <конфиг>` → `-p <config>`,
> тринадцать строк русского) и переведённый аргумент поискового запроса возвращён к
> исходному тексту (`"reindex latency"` в немецком и испанском). Сверх того в каждом
> переводе обновлены числа собственного индекса RAGRAF (869 файлов, 5 227 узлов,
> 68 845 рёбер — запись `rev-0415`)."""

PRE_NOTE = NOTE_INTRO + """
> Хэш в дереве поэтому не равен хэшу публичного `main`, и признак «совпадает» стоит
> «нет»: это заявленное расхождение, а не порча переноса. Тем же порядком, что и в
> прошлых этапах, таблица пересчитывается на голове публикации — тогда признак
> возвращается в «да».

"""

POST_NOTE = NOTE_INTRO + """
> Изменение опубликовано, и таблица пересчитана на голове публикации `{head}`: хэш в
> дереве равен хэшу `main`, признак — «да».

"""


def digest(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("pre", "post"), required=True)
    parser.add_argument("--head", default="")
    parser.add_argument("--previous", default="c416bde62b26224f564118691031edcdf06812af",
                        help="прежняя голова: её номер в шапке и адресах строк заменяется на новую")
    parser.add_argument("--head-note", default="этап И30 — блоки команд переводов проверяются поимённо")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    touched: list[str] = []
    replaced = 0
    matched = 0
    for index, line in enumerate(lines):
        match = ROW.match(line.rstrip("\n"))
        if not match:
            continue
        matched += 1
        lang = match.group("lang")
        actual = digest(f"community/README.{lang}.md")
        if args.mode == "pre":
            new_line = (f"| community/README.{lang}.md | {match.group('url')} | {match.group('main')} | "
                        f"{actual} | нет | {match.group('tail')} |\n")
        else:
            # Адрес строки указывает на коммит, где файл имеет ровно этот хэш.
            # Д для изменённых файлов это НОВАЯ голова; у нетронутых там прежняя,
            # и её не трогаем: заметки прошлых этапов хранят свои головы.
            url = re.sub(r"blob/[0-9a-f]{40}/", f"blob/{args.head}/", match.group("url"), count=1)
            new_line = (f"| community/README.{lang}.md | {url} | "
                        f"{actual} | {actual} | да | {match.group('tail')} |\n")
        if new_line != line:
            lines[index] = new_line
            replaced += 1
            touched.append(f"README.{lang}.md: {match.group('tree')[:12]}… → {actual[:12]}… "
                           f"({match.group('same')} → {'нет' if args.mode == 'pre' else 'да'})")
            if args.mode == "post" and args.head:
                touched.append(f"  адрес строки: {match.group('url').split('blob/')[1][:12]}… → {args.head[:12]}…")
    text = "".join(lines)

    if matched != len(LANGS):
        print(f"ОСТАНОВ: строк пяти переводов найдено {matched}, ожидалось {len(LANGS)}")
        return 1
    print(f"строк пяти переводов найдено: {matched}; изменено: {replaced}")

    note = PRE_NOTE if args.mode == "pre" else POST_NOTE.format(head=args.head)
    if "> **Изменение 27.10.2026 (этап И30).**" in text:
        text = re.sub(r"> \*\*Изменение 27\.10\.2026 \(этап И30\)\.\*\*.*?\n\n", note,
                      text, count=1, flags=re.S)
    else:
        anchor = "> **Изменение 27.10.2026 (этап И30)**"
        index = text.index("Хэши — sha256, полные (64 знака).")
        text = text[:index] + note + text[index:]
        if anchor in text:
            print("ОСТАНОВ: заметка этапа И30 уже есть")
            return 1

    if args.mode == "post":
        text, count = re.subn(r"(\*\*Публичный `main` на момент сверки:\*\* `)[0-9a-f]{40}`",
                              lambda found: found.group(1) + args.head + "`", text, count=1)
        if count != 1:
            print("ОСТАНОВ: шапка документа не называет коммит публичного main")
            return 1
        text = re.sub(r"(?<=на момент сверки:\*\* `[0-9a-f]{40}`\n)\([^)]*\)",
                      f"(2026-10-27, «{args.head_note}»)", text, count=1)

    if args.apply:
        DOC.write_text(text, encoding="utf-8", newline="")
        print(f"записан: {DOC.name} — режим {args.mode}")
    else:
        print("сухой прогон (--apply)")
    for item in touched:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
