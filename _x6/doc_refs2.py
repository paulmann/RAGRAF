"""Короткое имя файла в документе — не адрес: сверка читает его от корня.

Ловушка измерена раньше (SKILL.md:102-103): `pin.py:86` даёт `missing_file`,
потому что путь считается от корня проекта. Пишем полный путь.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\CONTRACT-PIN.md")
text = p.read_text(encoding="utf-8")
pairs = (("(`pin.py:86`)", "(`src/ragraf/pin.py:86`)"),
         ("(`pin.py:55`)", "(`src/ragraf/pin.py:55`)"))
for old, new in pairs:
    assert text.count(old) == 1, (old, text.count(old))
    text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN.md: короткие имена заменены полными путями")
