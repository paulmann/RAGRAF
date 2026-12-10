#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка tools/Invoke-ProjectDoctrine.ps1: сороковая запись реестра? нет — 39-я проверка.

Вставляет функцию Test-TableRows, дописывает её в реестр, обновляет шапку (число
проверок и абзац о поводе). Каждая замена обязана найтись ровно один раз.
Запуск: python patch_doctrine.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv
TARGET = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
FUNCTION_TEXT = Path(__file__).with_name("doctrine_fn.ps1.txt")

COUNT_OLD = "    38 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"
COUNT_NEW = "    39 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"

PARAGRAPH_ANCHOR = """    ДАННЫМИ (docs/03_implementation/commands.json). Граница названа и здесь:
    проверяется совпадение текста, а смысл команды и её выполнимость — нет;
    запуска команд у проверки не происходит.
"""

PARAGRAPH_NEW = """    ДАННЫМИ (docs/03_implementation/commands.json). Граница названа и здесь:
    проверяется совпадение текста, а смысл команды и её выполнимость — нет;
    запуска команд у проверки не происходит.

    27.10.2026 добавлена проверка ячеек таблиц переводов (Test-TableRows):
    внутри таблицы сравниваются ЗАЩИЩЁННЫЕ ЧАСТИ ЯЧЕЙКИ — обрамлённый код,
    адреса ссылок, числа (значением, а не текстом) и число разделителей `<br>`, —
    а не только число строк, которое считал section_profile в
    tools/check_translations.py (строка 193). Переводимый текст свободен, строка
    заголовка данными не считается. Правило разбора, виды колонок и строгость
    объявлены ДАННЫМИ (docs/03_implementation/tables.json). Граница названа и
    здесь: смысл и правильность ячейки не проверяются, отрисовка таблицы GitHub
    не воспроизводится.
"""

REGISTRY_OLD = """    'Test-CommandBlocks'
)"""
REGISTRY_NEW = """    'Test-CommandBlocks'
    'Test-TableRows'
)"""

INSERT_ANCHOR = "\n$script:CheckFunctions = @("


def patch(text: str) -> str:
    problems: list[str] = []
    if text.count(COUNT_OLD) != 1:
        problems.append(f"шапка: строка о числе проверок найдена {text.count(COUNT_OLD)} раз")
    if text.count(PARAGRAPH_ANCHOR) != 1:
        problems.append(f"шапка: абзац о блоках команд найден {text.count(PARAGRAPH_ANCHOR)} раз")
    if text.count(REGISTRY_OLD) != 1:
        problems.append(f"реестр: конец перечня найден {text.count(REGISTRY_OLD)} раз")
    if text.count(INSERT_ANCHOR) != 1:
        problems.append(f"точка вставки найдена {text.count(INSERT_ANCHOR)} раз")
    if "function Test-TableRows" in text:
        problems.append("функция Test-TableRows уже есть в файле")
    if problems:
        raise SystemExit("; ".join(problems))

    text = text.replace(COUNT_OLD, COUNT_NEW, 1)
    text = text.replace(PARAGRAPH_ANCHOR, PARAGRAPH_NEW, 1)
    function_text = FUNCTION_TEXT.read_text(encoding="utf-8").replace("\r\n", "\n").rstrip("\n")
    text = text.replace(
        INSERT_ANCHOR,
        "\n" + function_text + "\n\n$script:CheckFunctions = @(",
        1,
    )
    text = text.replace(REGISTRY_OLD, REGISTRY_NEW, 1)
    return text


def main() -> int:
    original = TARGET.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    updated = patch(original)
    registry = updated.split("$script:CheckFunctions = @(", 1)[1].split("\n)", 1)[0]
    entries = [item.strip().strip("'") for item in registry.splitlines()
               if item.strip().startswith("'")]
    print(f"записей в реестре после правки: {len(entries)}")
    print(f"последняя: {entries[-1]}")
    for name in ("Test-TableRows",):
        print(f"функция {name}: {'есть' if f'function {name}' in updated else 'НЕТ'}")
    if CHECK_ONLY:
        print("режим проверки: файл не записан")
        return 0
    TARGET.write_text(updated, encoding="utf-8", newline="\n")
    data = TARGET.read_bytes()
    print(f"{TARGET}: {len(data)} байт, BOM={data[:3] == b'\xef\xbb\xbf'}, "
          f"CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
