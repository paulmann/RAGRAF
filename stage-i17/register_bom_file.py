#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Регистрация нового инструмента в списке гигиены BOM/CRLF.

Список в `tools/check_bom_crlf.py` явный: файл, которого в нём нет, не
осматривается вовсе. Новый `tools/check_single_delivery.py` добавлен этапом И17 —
без этой строки он остался бы вне штатной очистки.

Запуск: python register_bom_file.py [--check]
"""

from __future__ import annotations

import sys
from pathlib import Path

PATH = Path(r"C:\AutoClaw\RAGRAF\tools\check_bom_crlf.py")
ANCHOR = '    "tools/check_bom_crlf.py",\n'
NEW = '    # Этап И17: документы единственной поставки и два уровня лицензии.\n    "tools/check_single_delivery.py",\n'


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if '"tools/check_single_delivery.py"' in text:
        print("уже зарегистрирован, записи нет")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"FAIL: якорь встречается {text.count(ANCHOR)} раз вместо 1")
        return 1
    if "--check" in sys.argv:
        print("осмотрено: 1\nпроверка якоря пройдена, записи нет")
        return 0
    PATH.write_text(text.replace(ANCHOR, ANCHOR + NEW), encoding="utf-8", newline="\n")
    print("осмотрено: 1\nстрока добавлена")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
