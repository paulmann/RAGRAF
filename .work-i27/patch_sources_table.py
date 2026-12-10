#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников: новые хэши пяти переводов и признак «совпадает = нет» до публикации.

Порядок честный: пока правка не опубликована, хэш дерева отличается от хэша
публичного `main`, и таблица это называет. После публикации тот же столбец
пересчитывается на новой голове и признак становится «да» (шаг повторного
пересчёта — отдельный запуск этого же скрипта с --published).
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = (Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--")
        else Path(r"C:\AutoClaw\RAGRAF"))
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
LANGS = ("ru", "de", "es", "hi", "zh")

ROW = re.compile(
    r"^\| community/README\.(?P<lang>[a-z]{2})\.md \| (?P<source>[^|]+) \| (?P<main>[0-9a-f]{64}) \| "
    r"(?P<tree>[0-9a-f]{64}) \| (?P<same>\S+) \| README\.[a-z]{2}\.md \|$"
)


def tree_hash(lang: str) -> str:
    return hashlib.sha256((ROOT / f"community/README.{lang}.md").read_bytes()).hexdigest()


def main() -> int:
    published = "--published" in sys.argv
    lines = DOC.read_text(encoding="utf-8").split("\n")
    changed = 0
    for index, line in enumerate(lines):
        match = ROW.match(line)
        if not match or match.group("lang") not in LANGS:
            continue
        lang = match.group("lang")
        tree = tree_hash(lang)
        main_hash = tree if published else match.group("main")
        same = "да" if (published or main_hash == tree) else "нет"
        new_line = (
            f"| community/README.{lang}.md | {match.group('source')} | {main_hash} | {tree} | "
            f"{same} | README.{lang}.md |"
        )
        if new_line != line:
            lines[index] = new_line
            changed += 1
            print(f"[ok] {lang}: дерево {tree[:12]}…, main {main_hash[:12]}…, совпадает={same}")
    if changed == 0:
        print("[warn] строки таблицы не изменились — либо таблица уже такая, либо образец разошёлся")
    DOC.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"строк обновлено: {changed}, режим: {'после публикации' if published else 'до публикации'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
