# -*- coding: utf-8 -*-
"""Внутренний документ о чекере: описание 33-й проверки приведено к новому устройству.

`docs/AGENTS-context.md` описывал проверку как «зеркало равно основному документу
плюс пять строк шапки» и называл 169 свойств. После этапа И23 зеркала нет,
состояний два, объявление живёт в данных, а свойств стало 185. Число 169 при этом
не «обновляется по памяти»: 185 — измеренное значение прогона (поле `осмотрено:`).

Запуск: python patch_agents_context.py <путь к docs/AGENTS-context.md>
"""
from __future__ import annotations

import sys
from pathlib import Path

OLD = """каждого перевода README объявлено и подтверждается — зеркало равно основному
документу плюс пять строк шапки, частичный перевод называет недостающее, ссылки
ведут в поставку (`tools/check_translations.py`, 169 свойств)."""

NEW = """каждого перевода README объявлено ДАННЫМИ (`docs/03_implementation/
translations.json`) и подтверждается фактом: полный перевод обязан совпасть с
основным документом числом разделов, профилем каждого раздела и набором ссылок,
не иметь ни одного признака неполноты и называть числа активной ревизии;
частичный — нести свой признак и перечень недостающего; ссылки ведут в поставку
(`tools/check_translations.py`, 185 свойств)."""


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к docs/AGENTS-context.md")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        print(f"ОТКАЗ: место найдено {count} раз")
        return 2
    path.write_bytes(text.replace(OLD, NEW, 1).encode("utf-8"))
    print(f"записано: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
