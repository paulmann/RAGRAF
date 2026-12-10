# -*- coding: utf-8 -*-
"""Подготовка publish_i25.py: копия публикатора этапа И24 с сообщением этапа И25."""
from __future__ import annotations

import io
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
source = HERE.parent / "stage-i24" / "publish_i24.py"
target = HERE / "publish_i25.py"
shutil.copy2(source, target)

text = io.open(target, encoding="utf-8").read()
old = 'MESSAGE = "этап И24 — испанский README переведён целиком, состояние объявлено полным"'
new = 'MESSAGE = "этап И25 — хинди-перевод README переведён целиком и объявлен полным"'
assert old in text, "сообщение И24 не найдено"
text = text.replace(old, new, 1)
text = text.replace("этапа И24", "этапа И25").replace("этап И24 (", "этап И25 (")
io.open(target, "w", encoding="utf-8", newline="\n").write(text)
import ast
ast.parse(text)
print("создан", target, "| синтаксис ок")
print([l for l in text.split("\n") if l.startswith("MESSAGE")])
