# -*- coding: utf-8 -*-
"""Перенумеровать разделы CONTRACT-PIN.md после вставки двух новых."""
import pathlib

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
subs = [
    ("## 6. Чего пин НЕ видит", "## 6. Чего пин НЕ видит"),
    ("## 6. Замеры", "## 7. Замеры"),
    ("## 7. Откат", "## 8. Откат"),
    ("Подробности -\n`src/ragraf/contract_diff.py`", "Подробности —\n`src/ragraf/contract_diff.py`"),
]
for old, new in subs:
    if old == new:
        continue
    count = text.count(old)
    print(count, old)
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
