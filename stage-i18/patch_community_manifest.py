# -*- coding: utf-8 -*-
"""Community-поставка: брокер и его проверка исключены (этап И18)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "tools" / "release" / "manifest.toml"

ANCHOR = (
    '[[exclude]]\n'
    'pattern = "tests/test_quality_loop.py"\n'
    'state = "active"\n'
    'why = "проверка закрытого модуля: импортирует src/ragraf/quality_loop.py, '
    'которого в Community нет"\n'
)

ADD = (
    ANCHOR
    + '\n'
    + '[[exclude]]\n'
    + 'pattern = "src/ragraf/broker.py"\n'
    + 'state = "active"\n'
    + 'why = "закрытый модуль закрытой поставки: брокер секретов (выдача по запросу '
      'и плановая смена). Хранилище секретов остаётся в Community — платное здесь '
      'служба. Возвращается объявлением pro_only в manifest-enterprise.toml"\n'
    + '\n'
    + '[[exclude]]\n'
    + 'pattern = "tests/test_broker.py"\n'
    + 'state = "active"\n'
    + 'why = "проверка закрытого модуля: импортирует src/ragraf/broker.py, которого '
      'в Community нет"\n'
)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if '"src/ragraf/broker.py"' in text:
        print("исключение уже есть — правка не нужна")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"ОШИБКА: якорь встречается {text.count(ANCHOR)} раз")
        return 2
    TARGET.write_text(text.replace(ANCHOR, ADD, 1), encoding="utf-8", newline="")
    print("исключения добавлены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
