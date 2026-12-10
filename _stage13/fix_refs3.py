#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Третья часть правки ссылок этапа 13: абзац про сторожа в AGENTS-context.md.

Все номера ниже получены поиском по `src/ragraf/watch.py` после правок этапа
(строки сдвинулись: добавлены `CorpusState`, `current_state`, `state=` и
`recorded=` в `run_reindex`, лечение отпечатка в `check`). Замена идёт с
подсчётом вхождений; запись — `<файл>.new` + `os.replace`.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

BACKTICK = chr(96)

#: (что искать, чем заменить) — только номера, текст утверждений не меняется.
PAIRS: list[tuple[str, str]] = [
    ("src/ragraf/watch.py:762", "src/ragraf/watch.py:917"),      # FINGERPRINT_NAME
    ("src/ragraf/watch.py:770", "src/ragraf/watch.py:925"),      # def write_fingerprint
    ("src/ragraf/watch.py:792", "src/ragraf/watch.py:1017"),     # verified_by = "fingerprint"
    ("src/ragraf/watch.py:797", "src/ragraf/watch.py:1022"),     # def record_index_run
    (BACKTICK + ":844" + BACKTICK, BACKTICK + ":1072" + BACKTICK),   # вызов в record_index_run
    (BACKTICK + ":568" + BACKTICK, BACKTICK + ":693" + BACKTICK),    # def run_reindex
    (BACKTICK + ":601-613" + BACKTICK, BACKTICK + ":866" + BACKTICK),  # отпечаток в run_reindex
    (BACKTICK + ":578-579" + BACKTICK, BACKTICK + ":642-643" + BACKTICK),  # пороги накопления
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    for old, new in PAIRS:
        count = text.count(old)
        print(f"{old!r} -> {new!r}: вхождений {count}")
        if count:
            text = text.replace(old, new)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
