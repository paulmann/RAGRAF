# -*- coding: utf-8 -*-
"""§1а: число разделов в абзаце о немецком переводе — 12, а не 11.

Оглавление, добавленное по своду скилла, стало двенадцатым разделом `##` во всех
трёх документах. Абзац писался до него, и число в нём разошлось с фактом.

Запуск: python fix_section_numbers.py <путь к RELEASE-SOURCES.md>
"""
from __future__ import annotations

import sys
from pathlib import Path

PAIRS = [
    (
        "частичным: 13 разделов вместо 11, содержание 0.3.x",
        "частичным: 13 разделов вместо 12, содержание 0.3.x",
    ),
    (
        "0.4.0 и основной документ; число разделов `##` (11) и подразделов `###` (7) совпадает с",
        "0.4.0 и основной документ; число разделов `##` (12) и подразделов `###` (7) совпадает с",
    ),
]


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к RELEASE-SOURCES.md")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    for old, new in PAIRS:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: место найдено {count} раз: {old[:60]!r}")
            return 2
        text = text.replace(old, new, 1)
    path.write_bytes(text.encode("utf-8"))
    print(f"записано: {path} ({len(text.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
