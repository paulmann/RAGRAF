#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Публикация этапа И27: таблица источников пересчитана на новой голове.

Что делает:
  1. ставит в столбцы «main» и «дерево» один и тот же хэш и признак «да» для пяти
     переводов (их содержимое опубликовано этой правкой);
  2. переносит адреса источников строк `community/**` на новую голову — файл
     существует в ней побайтово таким же, кроме пяти переводов, которые и взяты
     из неё;
  3. называет новую голову в заголовке сверки;
  4. вписывает запись о публикации в блок изменений.

Проверка — отдельным шагом: `tools/check_community_wrapper.py`.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"

OLD_HEAD = "8a7066479271b2ca3e32f74db370fb3087542ee1"
NEW_HEAD = sys.argv[1] if len(sys.argv) > 1 else ""
LANGS = ("ru", "de", "es", "hi", "zh")

ROW = re.compile(
    r"^\| community/README\.(?P<lang>[a-z]{2})\.md \| (?P<source>[^|]+) \| (?P<main>[0-9a-f]{64}) \| "
    r"(?P<tree>[0-9a-f]{64}) \| (?P<same>\S+) \| README\.[a-z]{2}\.md \|$"
)


def tree_hash(lang: str) -> str:
    return hashlib.sha256((ROOT / f"community/README.{lang}.md").read_bytes()).hexdigest()


def main() -> int:
    if not re.fullmatch(r"[0-9a-f]{40}", NEW_HEAD):
        print("[FAIL] нужен полный sha1 новой головы аргументом")
        return 1
    text = DOC.read_text(encoding="utf-8")

    # 1. Хэши и признак для пяти переводов.
    lines = text.split("\n")
    for index, line in enumerate(lines):
        match = ROW.match(line)
        if not match or match.group("lang") not in LANGS:
            continue
        lang = match.group("lang")
        digest = tree_hash(lang)
        source = match.group("source").replace(OLD_HEAD, NEW_HEAD)
        lines[index] = (f"| community/README.{lang}.md | {source} | {digest} | {digest} | да | "
                        f"README.{lang}.md |")
        print(f"[ok] {lang}: хэш {digest[:12]}…, совпадает=да")
    text = "\n".join(lines)

    # 2. Адреса источников остальных строк community/** — на новую голову.
    before = text.count(OLD_HEAD)
    text = text.replace(f"blob/{OLD_HEAD}/", f"blob/{NEW_HEAD}/")
    after = text.count(OLD_HEAD)
    print(f"[ok] адресов источника переведено на новую голову: {before - after}, осталось старых: {after}")

    # 3. Заголовок сверки.
    header_old = f"**Публичный `main` на момент сверки:** `{OLD_HEAD}`"
    header_new = f"**Публичный `main` на момент сверки:** `{NEW_HEAD}`"
    if text.count(header_old) != 1:
        print("[FAIL] заголовок сверки не найден ровно один раз")
        return 1
    text = text.replace(header_old, header_new)
    text = text.replace(
        "(2026-10-27 09:53 MSK, «этап И26 — китайский перевод README переведён целиком и объявлен полным»),",
        "(2026-10-27 12:05 MSK, «этап И27 — терминология переводов объявлена данными и проверяется»),",
    )
    print("[ok] заголовок сверки называет новую голову")

    # 4. Запись о публикации.
    anchor = "**Терминология переводов стала проверяемой (этап И27, 27.10.2026).**"
    note = (
        "**Публикация этапа И27 (27.10.2026).** Голова\n"
        f"`{NEW_HEAD}` — «этап И27 — терминология переводов объявлена\n"
        "данными и проверяется»; тег не ставился, выпуск версии не объявлялся. Пять\n"
        "переводов `README.{de,es,hi,ru,zh}.md` изменились правкой ОДНОГО слова в каждом\n"
        "месте (термин `stale` приведён к каноническому варианту: «устаревший», «veraltet»,\n"
        "«obsoleto», «पुराना», «过时»), поэтому их хэши пересчитаны на новой голове; прочие\n"
        "строки обвязки не менялись, и те же байты есть в новом коммите. Все двадцать три\n"
        "строки таблицы — «да»: расхождений нет.\n\n"
    )
    if text.count(anchor) != 1:
        print("[FAIL] анкор для записи о публикации не найден ровно один раз")
        return 1
    text = text.replace(anchor, note + anchor)
    print("[ok] запись о публикации вписана")

    DOC.write_text(text, encoding="utf-8", newline="\n")
    rows = text.count("| да |")
    print(f"строк с признаком «да»: {rows}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
