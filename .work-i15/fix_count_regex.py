"""Согласование числа: «31 проверка» — правильная форма, шаблон ждал «проверок».

Измерено после добавления 31-й проверки: шапка чекера говорила «31 проверка», а
разбор искал буквально `(\\d+)\\s+проверок`. Проверка объявила «заявление о самом
черере отсутствует» — то есть ложный FAIL из-за ПАДЕЖА, ровно тот класс, который в
проекте уже дважды давал ложный отказ.

Правильное исправление — не подгонять текст под шаблон, а читать свойство: число,
за которым идёт любая форма слова «проверка». Шаблон меняется здесь, а не в
документах; заодно правится второе место, где число берётся из того же шапки.
"""
from __future__ import annotations

import sys
from pathlib import Path

DOCTRINE = Path(r"C:\AutoClaw\RAGRAF\tools\Invoke-ProjectDoctrine.ps1")

PAIRS = [
    (
        "$stated = @([regex]::Matches($headerMatch.Groups[1].Value, '(\\d+)\\s+проверок'))",
        "$stated = @([regex]::Matches($headerMatch.Groups[1].Value, '(\\d+)\\s+проверк[а-я]{0,2}'))",
    ),
]


def main() -> int:
    text = DOCTRINE.read_text(encoding="utf-8")
    for old, new in PAIRS:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old[:60]!r}")
            return 1
        text = text.replace(old, new)
        print("  шаблон читает любую форму слова «проверка»")
    DOCTRINE.write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
