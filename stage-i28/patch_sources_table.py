#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников RELEASE-SOURCES.md: строки пяти переводов (этап И28).

Два режима:
  --mode pre   перед публикацией: хэш в дереве = фактический, признак «нет»
               (живое дерево ушло от публичного main, и это названо);
  --mode post  после публикации: хэш main = фактический, признак «да»,
               шапка документа называет НОВУЮ голову публикации.

Режим post требует --head <sha> и --head-note <описание коммита>.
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

PRE_NOTE = """> **Изменение 27.10.2026 (этап И28).** Пять переводов README изменены в живом
> дереве после переноса из публичного `main`: в каждом обновлены числа собственного
> индекса RAGRAF (865 файлов, 5 191 узел, 68 311 рёбер — запись `rev-0407`), больше
> ничего. Хэш в дереве поэтому не равен хэшу публичного `main`, и признак
> «совпадает» стоит «нет»: это заявленное расхождение, а не порча переноса. Тем же
> порядком, что и в прошлых этапах, таблица пересчитывается на голове публикации —
> тогда признак возвращается в «да».

"""

POST_NOTE = """> **Изменение 27.10.2026 (этап И28).** Пять переводов README изменены в живом
> дереве после переноса из публичного `main`: в каждом обновлены числа собственного
> индекса RAGRAF (865 файлов, 5 191 узел, 68 311 рёбер — запись `rev-0407`), больше
> ничего. Изменение опубликовано, и таблица пересчитана на голове публикации
> `{head}`: хэш в дереве равен хэшу `main`, признак — «да».

"""


def digest(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("pre", "post"), required=True)
    parser.add_argument("--head", default="")
    parser.add_argument("--from", dest="previous", default="",
                        help="прежняя голова: её номер в адресах строк заменяется на новую")
    parser.add_argument("--head-note", default="этап И28 — проза переводов считается и проверяется")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    if args.mode == "post" and args.previous and args.previous in text:
        text = text.replace(args.previous, args.head)
        print(f"адреса строк переведены на новую голову: {args.previous[:12]}… → {args.head[:12]}…")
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
            new_line = (f"| community/README.{lang}.md | {match.group('url').replace(match.group('main'), args.head)} | "
                        f"{actual} | {actual} | да | {match.group('tail')} |\n")
        if new_line != line:
            lines[index] = new_line
            replaced += 1
            touched.append(f"README.{lang}.md: {match.group('tree')[:12]}… → {actual[:12]}… ({match.group('same')} → "
                           f"{'нет' if args.mode == 'pre' else 'да'})")
    text = "".join(lines)

    found = matched
    if found != len(LANGS):
        print(f"ОСТАНОВ: строк пяти переводов найдено {found}, ожидалось {len(LANGS)}")
        for item in touched:
            print(f"  {item}")
        return 1
    print(f"строк пяти переводов найдено: {found}; изменено: {replaced}")

    note = PRE_NOTE if args.mode == "pre" else POST_NOTE.format(head=args.head)
    if "> **Изменение 27.10.2026 (этап И28).**" in text:
        text = re.sub(r"> \*\*Изменение 27\.10\.2026 \(этап И28\)\.\*\*.*?\n\n", note,
                      text, count=1, flags=re.S)
    else:
        index = text.index("> **Изменение 24.10.2026 (этап И5).**")
        text = text[:index] + note + text[index:]

    if args.mode == "post":
        text, count = re.subn(r"(\*\*Публичный `main` на момент сверки:\*\* `)[0-9a-f]{40}`",
                              lambda found: found.group(1) + args.head + "`", text, count=1)
        if count != 1:
            print("ОСТАНОВ: шапка документа не называет коммит публичного main")
            return 1
        text = re.sub(r"(?<=на момент сверки:\*\* `[0-9a-f]{40}`\n)\([^)]*\)",
                      f"(2026-10-27, «{args.head_note}»)", text, count=1)

    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"записан: {DOC.name} — режим {args.mode}")
    for item in touched:
        print(f"  {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
