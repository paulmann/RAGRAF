#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вторая часть правки ссылок этапа 13: строки, сдвинутые правками кода.

`docs/AGENTS-context.md` ссылается на код номерами строк, и правка ядра их
сдвигает. Здесь — точный список с заменой и проверкой числа вхождений; запись
через `<файл>.new` + `os.replace`.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

BACKTICK = chr(96)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "AGENTS-context.md"
    text = path.read_text(encoding="utf-8")
    pairs = [
        ("src/ragraf/facade.py:931", "src/ragraf/facade.py:932"),
        (BACKTICK + ":1821" + BACKTICK, BACKTICK + ":1822" + BACKTICK),
        (BACKTICK + ":1134" + BACKTICK, BACKTICK + ":1135" + BACKTICK),
        ("src/ragraf/corpus.py:349", "src/ragraf/corpus.py:371"),
        ("src/ragraf/watch.py:805", "src/ragraf/watch.py:968"),
    ]
    for old, new in pairs:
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
