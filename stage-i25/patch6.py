# -*- coding: utf-8 -*-
"""Починка склейки в шапке RELEASE-SOURCES.md и в самом пересчётщике таблицы.

Дефект измерен: в блоке заголовка элементы списка `block` записаны соседними
строковыми литералами, и Python их СКЛЕИВАЕТ, если после закрывающей кавычки нет
запятой. В строке «целиком и объявлен полным»),» запятая оказалась ВНУТРИ строки,
поэтому три элемента слились в один: «…объявлен полным»),репозиторий https://…».
Документ получил строку без перевода строки, а сам пересчётщик повторил бы это
при следующем прогоне.

Запуск: python patch6.py [--dry]
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "sources_table_i25.py"
DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")

BROKEN_SCRIPT = '            "целиком и объявлен полным»),"'
FIXED_SCRIPT = '            "целиком и объявлен полным»),",'
GLUE = "объявлен полным»),репозиторий"

dry = "--dry" in sys.argv

text = io.open(SCRIPT, encoding="utf-8").read()
if BROKEN_SCRIPT in text:
    text = text.replace(BROKEN_SCRIPT, FIXED_SCRIPT, 1)
    if not dry:
        io.open(SCRIPT, "w", encoding="utf-8", newline="\n").write(text)
    print("пересчётщик: запятая вынесена за кавычку")
else:
    print("пересчётщик: строка уже в порядке или не найдена")

doc = io.open(DOC, encoding="utf-8").read()
if GLUE in doc:
    fixed = doc.replace(GLUE, "объявлен полным»),\nрепозиторий", 1)
    if dry:
        print("--- репетиция: строка документа ---")
        print(next(l for l in fixed.split("\n") if "репозиторий https" in l))
    else:
        io.open(DOC, "w", encoding="utf-8", newline="\n").write(fixed)
        print("документ: строка разделена")
else:
    print("документ: склейки нет")

if not dry:
    import ast
    ast.parse(io.open(SCRIPT, encoding="utf-8").read())
    print("синтаксис пересчётщика ок")
