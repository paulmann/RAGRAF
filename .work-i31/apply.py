#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Копирование файлов этапа из рабочего каталога в живое дерево (LF, без BOM).

Запуск: python apply.py <пары источник=приёмник> [...]
Пути — абсолютные. Переводы строк приводятся к LF, BOM снимается.
"""
from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if not argv:
        print("укажите пары источник=приёмник")
        return 2
    for item in argv:
        source, _, target = item.partition("=")
        src, dst = Path(source), Path(target)
        if not src.is_file():
            print(f"нет источника: {src}")
            return 1
        text = src.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8", newline="\n")
        data = dst.read_bytes()
        bom = data[:3] == b"\xef\xbb\xbf"
        crlf = b"\r\n" in data
        print(f"{dst} — {len(data)} байт, BOM={bom}, CRLF={crlf}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
