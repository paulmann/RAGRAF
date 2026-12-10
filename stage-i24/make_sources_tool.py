"""Копия sources_table.py этапа И22 с шапкой и каталогом клона этапа И24."""
from __future__ import annotations

import io
import sys

SRC = r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i22\sources_table.py"
DST = r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i24\sources_table_i24.py"

OLD = (
    '            f"({now:%Y-%m-%d %H:%M} MSK, «этап И23 — основной README.md переведён на "\n'
    '            "английский, ru и de объявлены полными переводами»),",'
)
NEW = (
    '            f"({now:%Y-%m-%d %H:%M} MSK, «этап И24 — испанский перевод README переведён "\n'
    '            "целиком и объявлен полным»),",'
)

text = io.open(SRC, encoding="utf-8").read()
if text.count(OLD) != 1:
    print(f"ОТКАЗ: шапка этапа не найдена ({text.count(OLD)} совпадений)")
    sys.exit(1)
text = text.replace(OLD, NEW).replace("ragraf-pub-i23", "ragraf-pub-i24")
io.open(DST, "w", encoding="utf-8", newline="\n").write(text)
print(f"записано: {DST}")
