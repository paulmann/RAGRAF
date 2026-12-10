#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Точечная правка ссылок `файл:строка` после правок этапа 13.

Зачем отдельным файлом: строки ссылок содержат обратные кавычки, и правка из
командной строки PowerShell их съедает. Здесь — обычные строки Python, замена
с проверкой «сколько вхождений поменялось», и запись через `<файл>.new` +
`os.replace`.

Запуск: python _stage13/fix_refs.py [--root C:\\AutoClaw\\RAGRAF]
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        print(f"  {path.name}: {old!r} → {new!r} (вхождений {count})")
        if count:
            text = text.replace(old, new)
    new_path = path.with_name(path.name + ".new")
    new_path.write_text(text, encoding="utf-8", newline="\n")
    os.replace(new_path, path)
    print(f"  записано: {path} {path.stat().st_size} байт")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)

    print("AGENTS.md:")
    patch(root / "AGENTS.md", [
        ("src/ragraf/watch.py:253", "src/ragraf/watch.py:254"),
        ("src/ragraf/watch.py:859", "src/ragraf/watch.py:1022"),
    ])

    print("docs/AGENTS-context.md:")
    patch(root / "docs" / "AGENTS-context.md", [
        ("src/ragraf/watch.py:208", "src/ragraf/watch.py:254"),
        ("src/ragraf/watch.py:623", "src/ragraf/watch.py:262"),
    ])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
