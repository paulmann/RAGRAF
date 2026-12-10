# -*- coding: utf-8 -*-
"""X13: числа навыка (78 операций / 85 инструментов) и строка про журнал смен."""
import pathlib

# 1. reference/operations.md — числа и новая строка таблицы.
path = pathlib.Path("docs/skills/ragraf-core/reference/operations.md")
text = path.read_text(encoding="utf-8")
pairs = [("Фасад объявляет **76 операций** вида", "Фасад объявляет **78 операций** вида"),
         ("инструментов агента — **83 инструмента** с префиксом", "инструментов агента — **85 инструментов** с префиксом")]
for old, new in pairs:
    if text.count(old) != 1:
        raise SystemExit(f"якорь не найден один раз: {old!r} ({text.count(old)})")
    text = text.replace(old, new)

anchor = "| Журнал прогонов распух | `quality_prune` (издание pro) |"
row = ("| Кто и когда менял контракт | `contract_pin_history` (издание enterprise) | "
       "каждая смена описания отдельной строкой: имя, вид контракта, автор, отметка "
       "времени, возраст, `previous_hash`; сверху счётчик смен по авторам и объектам, "
       "срок хранения назван в ответе | качества работы: это счётчик смен, а одна "
       "смена может быть крупной правкой; пустая история называется отдельно |\n")
if "contract_pin_history" not in text:
    if text.count(anchor) != 1:
        raise SystemExit("якорь таблицы не найден один раз")
    text = text.replace(anchor, row + anchor)
    print("operations.md: строка contract_pin_history добавлена")
path.write_text(text, encoding="utf-8", newline="\n")

# 2. SKILL.md — выделенные болдом действующие числа.
path = pathlib.Path("docs/skills/ragraf-core/SKILL.md")
text = path.read_text(encoding="utf-8")
pairs = [("**83 инструмента**", "**85 инструментов**"), ("**76 операций**", "**78 операций**")]
for old, new in pairs:
    count = text.count(old)
    print("SKILL.md", old, count)
    if count != 1:
        raise SystemExit(f"ожидалось одно совпадение {old!r}, найдено {count}")
    text = text.replace(old, new)
if "X13" not in text:
    text = text.replace(
        "Действующие числа на 09.11.2026 — **85 инструментов**",
        "Действующие числа на 10.11.2026 — **85 инструментов**")
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
