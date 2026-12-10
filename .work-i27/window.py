#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Печатает одинаковые окна строк из README.md и пяти переводов."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
FILES = {
    "en": ROOT / "README.md",
    "ru": ROOT / "community" / "README.ru.md",
    "de": ROOT / "community" / "README.de.md",
    "es": ROOT / "community" / "README.es.md",
    "hi": ROOT / "community" / "README.hi.md",
    "zh": ROOT / "community" / "README.zh.md",
}


def main() -> int:
    needle_lang = sys.argv[1]
    needle = sys.argv[2]
    width = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    anchor = FILES[needle_lang].read_text(encoding="utf-8").splitlines()
    spot = next((i for i, line in enumerate(anchor, 1) if needle in line), None)
    if spot is None:
        print(f"не найдено {needle!r} в {needle_lang}")
        return 1
    for lang, path in FILES.items():
        lines = path.read_text(encoding="utf-8").splitlines()
        low = max(1, spot - width)
        high = min(len(lines), spot + width)
        print("=" * 60, lang, f"строки {low}..{high} (всего {len(lines)})")
        for index in range(low, high + 1):
            print(f"{index:5d}: {lines[index - 1]}")
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
