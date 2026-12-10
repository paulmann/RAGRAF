"""Числа индекса в шести документах — по активной записи ревизии.

Причина: полная переиндексация без сервера Joern идёт обходным путём и даёт
другое число рёбер (67 721 → 67 828, замер rev-0392 и rev-0393: одинаково).
Документ обязан называть активную ревизию, иначе гейт публикации отказывает.
"""
from __future__ import annotations

import io
import sys

FILES = [
    r"C:\AutoClaw\RAGRAF\README.md",
    r"C:\AutoClaw\RAGRAF\community\README.ru.md",
    r"C:\AutoClaw\RAGRAF\community\README.de.md",
    r"C:\AutoClaw\RAGRAF\community\README.es.md",
    r"C:\AutoClaw\RAGRAF\community\README.hi.md",
    r"C:\AutoClaw\RAGRAF\community\README.zh.md",
]

OLD_EDGES = "67 721"
NEW_EDGES = "67 828"
OLD_REV = "rev-0385"
NEW_REV = "rev-0393"

problems = 0
for path in FILES:
    text = io.open(path, encoding="utf-8", newline="").read()
    edges = text.count(OLD_EDGES)
    rev = text.count(OLD_REV)
    if edges != 1 or rev != 1:
        print(f"ОТКАЗ: {path}: «{OLD_EDGES}» встречается {edges} раз, "
              f"«{OLD_REV}» — {rev} раз; ожидалось по одному")
        problems += 1
        continue
    updated = text.replace(OLD_EDGES, NEW_EDGES).replace(OLD_REV, NEW_REV)
    io.open(path, "w", encoding="utf-8", newline="").write(updated)
    print(f"обновлено: {path}")

print()
print("файлов с отказом:", problems)
sys.exit(1 if problems else 0)
