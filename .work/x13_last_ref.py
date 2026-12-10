# -*- coding: utf-8 -*-
"""Последний адрес: «Каноническая форма» ведёт к описанию (def description)."""
import pathlib

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
old = "Каноническая форма (`src/ragraf/pin.py:119`)"
new = "Каноническая форма (`src/ragraf/pin.py:158`)"
print("совпадений:", text.count(old))
if text.count(old) != 1:
    raise SystemExit("якорь не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("записано")
