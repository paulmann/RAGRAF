"""Две последние адресные правки X5 (по замеру).

Причина отдельного файла: `python -c` в pwsh съедает обратные кавычки и
экранирование, поэтому правки текста с бэктиками делаются файлом.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\AGENTS-context.md")
text = p.read_text(encoding="utf-8")
pairs = [
    ("(`src/ragraf/facade.py:2518` — сам конверт, `:2518` — единая точка сборки",
     "(`src/ragraf/facade.py:618` — сам конверт, `:2518` — единая точка сборки"),
    ("(`src/ragraf/cli.py:33`, `:576-598`)",
     "(`src/ragraf/cli.py:33`, `:603-623`)"),
]
for old, new in pairs:
    count = text.count(old)
    if count != 1:
        print(f"!! образец {count} раз: {old[:60]}")
        continue
    text = text.replace(old, new, 1)
    print(f"{old[:50]} -> {new[:50]}")
p.write_text(text, encoding="utf-8", newline="\n")
