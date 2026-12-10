# -*- coding: utf-8 -*-
"""Этап 3.1, часть 3: правило чисел не видело «проверок».

Измерено: `NUMBER_CLAIM = (\\d+)\\s*(операци|инструмент|проверк)` не совпадает со
словом «проверок» — после числительного 5 и больше по-русски пишут именно так
(«45 проверок»), а форма «проверк…» в этом слове не встречается вовсе: п-р-о-в-е-р-о-к.
Поэтому строка `repair.md:201` «**0 ошибок, 0 предупреждений, 45 проверок**» для
правила выглядела как «числовых заявлений нет» — то есть проверка молчала там, где
должна была говорить.

Правка: основа слова вместо точной формы, и вид числа определяется по основе.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"
PATH = LIVE / "tools" / "check_skill_variants.py"

OLD_HEAD = '''# Числовые заявления, которые копия обязана разделять с кодом.
NUMBER_CLAIM = re.compile(r"(\\d+)\\s*(операци|инструмент|проверк)")
NUMBER_KIND = {"операци": "ops", "инструмент": "tools", "проверк": "checks"}
'''

NEW_HEAD = '''# Числовые заявления, которые файл навыка обязан разделять с кодом.
# Основа слова, а не точная форма: после числа 5 и больше по-русски пишут
# «проверок», «операций», «инструментов», и точная форма «проверк» в слове
# «проверок» не встречается вообще (п-р-о-в-е-р-о-к). Замер 01.11.2026: из-за
# этого строка «45 проверок» считалась отсутствием числового заявления.
NUMBER_CLAIM = re.compile(r"(\\d+)\\s*(операци|инструмент|провер)")


def claim_kind(word: str) -> str:
    """Вид числа по основе слова: ops, tools или checks."""
    if word.startswith("операци"):
        return "ops"
    if word.startswith("инструмент"):
        return "tools"
    return "checks"
'''

OLD_FIRST = '''        for match in claims:
            stated = int(match.group(1))
            kind_key = NUMBER_KIND[match.group(2)]
            actual = len(counts["tools"]) if kind_key == "tools" else int(counts[kind_key])
'''

NEW_FIRST = '''        for match in claims:
            stated = int(match.group(1))
            kind_key = claim_kind(match.group(2))
            actual = len(counts["tools"]) if kind_key == "tools" else int(counts[kind_key])
'''

OLD_SECOND = '''        for match in claims:
            stated = int(match.group(1))
            kind_key = NUMBER_KIND[match.group(2)]
            actual = counts[kind_key]
            if kind_key == "tools":
                actual = len(counts["tools"])
'''

NEW_SECOND = '''        for match in claims:
            stated = int(match.group(1))
            kind_key = claim_kind(match.group(2))
            actual = counts[kind_key]
            if kind_key == "tools":
                actual = len(counts["tools"])
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    for old, new, label in ((OLD_HEAD, NEW_HEAD, "основа слова в NUMBER_CLAIM"),
                            (OLD_FIRST, NEW_FIRST, "вид числа: правило источника"),
                            (OLD_SECOND, NEW_SECOND, "вид числа: правило копии")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{label}: вхождений {count} (нужно одно)")
        text = text.replace(old, new, 1)
        print(f"  {label}")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(PATH, BACKUP / PATH.name)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
