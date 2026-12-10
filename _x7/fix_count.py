"""Сводка: число проверенных ссылок — по текущему прогону (324), а не по прошлому."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\STAGES-X1-X6.md")
text = p.read_text(encoding="utf-8")
old = "268 ссылок / 0 неверных"
new = "324 ссылки / 0 неверных"
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("сводка: число ссылок обновлено")
