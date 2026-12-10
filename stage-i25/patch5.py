# -*- coding: utf-8 -*-
"""Починка строки сообщения: в предыдущей правке потерялась закрывающая кавычка."""
from __future__ import annotations

import io
from pathlib import Path

PATH = Path(__file__).resolve().parent / "sources_table_i25.py"
text = io.open(PATH, encoding="utf-8").read()
broken = '            "целиком и объявлен полным»),'
fixed = '            "целиком и объявлен полным»),' + '"'
assert broken in text and fixed not in text, "строка не найдена или уже починена"
text = text.replace(broken, fixed, 1)
io.open(PATH, "w", encoding="utf-8", newline="\n").write(text)
import ast
ast.parse(text)
print("починено, синтаксис ок")
print([l for l in text.split("\n") if "объявлен полным" in l])
