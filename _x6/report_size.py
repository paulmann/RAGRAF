"""Отчёт X6: размер модуля — по замеру (после правки возраста пина файл вырос)."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\plans\X6-REPORT-2026-11-09.md")
text = p.read_text(encoding="utf-8")
old = "### 2.1 Модуль `src/ragraf/pin.py` (новый, 17 005 Б)"
new = "### 2.1 Модуль `src/ragraf/pin.py` (новый, 17 325 Б)"
if text.count(old) == 1:
    p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print("отчёт: размер модуля обновлён")
else:
    print(f"образцов {text.count(old)}")
