"""Якорь пары в check_line_refs записан как экранированная строка: правим по части.

Файл хранит якоря в виде `"\\u043f\\u0440..."`, поэтому искомый фрагмент —
просто номер адреса внутри второй строки объявления пары.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
lines = p.read_text(encoding="utf-8").split("\n")
target = None
for index, text in enumerate(lines):
    if "RAGRAF_CATALOG_DIR=str(state_dir)" in text:
        # Объявление пары занимает две строки: якорь на предыдущей.
        candidate = index - 1
        if "tools/check_all.py:384" in lines[candidate]:
            target = candidate
            break
if target is None:
    raise SystemExit("объявление пары не найдено")
before = lines[target]
lines[target] = before.replace("tools/check_all.py:384", "tools/check_all.py:385")
p.write_text("\n".join(lines), encoding="utf-8", newline="\n")
print(f"строка {target + 1}: обновлена")
