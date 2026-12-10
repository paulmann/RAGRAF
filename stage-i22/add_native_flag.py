# -*- coding: utf-8 -*-
"""Добавляет `native_cyrillic: true` русскому переводу в генераторе объявления."""
from __future__ import annotations

import sys
from pathlib import Path

OLD = '''        "state": "full",
        "version": "0.4.0",
        "note": (
            "русская версия'''
NEW = '''        "state": "full",
        "version": "0.4.0",
        "native_cyrillic": True,
        "note": (
            "русская версия'''


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к make_translations_json.py")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        print(f"ОТКАЗ: место найдено {count} раз")
        return 2
    path.write_bytes(text.replace(OLD, NEW, 1).encode("utf-8"))
    print(f"добавлено: native_cyrillic для русского перевода ({path})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
