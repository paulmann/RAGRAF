# -*- coding: utf-8 -*-
"""Перенос якорей пар в чекере ссылок: строки документа сдвинулись правкой X6."""
import pathlib

path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
subs = [
    ("src/ragraf/pin.py:229` — наблюдение хеша на вызове; подтверждение — "
     "`src/ragraf/pin.py` | `tests/test_contract_pin.py` (42 свойства) |",
     "src/ragraf/pin.py:248` — наблюдение хеша на вызове; подтверждение — "
     "`src/ragraf/pin.py` | `tests/test_contract_pin.py` (62 проверки) |"),
    ("src/ragraf/surface.py:134` — счёт операций из AST | `tests/test_documented_numbers.py`",
     "src/ragraf/surface.py:167` — счёт операций из AST | `tests/test_documented_numbers.py`"),
    ("для `unknown_name` есть (`src/ragraf/pin.py:229`), для ошибок аргументов не вызывалось",
     "для `unknown_name` есть (`src/ragraf/pin.py:248`), для ошибок аргументов не вызывалось"),
]
for old, new in subs:
    count = text.count(old)
    print(count, old[:60])
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
