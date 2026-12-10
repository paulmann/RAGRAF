from __future__ import annotations

import pathlib

path = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\INTEGRATION.md")
text = path.read_text(encoding="utf-8")
pairs = [
    ("Сервер объявляет **75 инструментов**", "Сервер объявляет **77 инструментов**"),
    ("— и три инструмента контура качества (издание pro):— и три инструмента "
     "контура качества (издание pro):", "— и три инструмента контура качества "
     "(издание pro):"),
]
for old, new in pairs:
    print(text.count(old), "x", old[:60])
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
