# -*- coding: utf-8 -*-
"""Починка: русская фраза о числах и явный вид каждой формы в update_numbers.py.

Что произошло (измерено). `update_numbers.py` восстанавливал строку по числу
групп образца: семь групп — «есть префикс», шесть — «префикса нет». У русской
формы групп шесть, но префикс есть, поэтому числа вставились дважды:
«собственный 8608605 1585 15867 72167 721 (». Причина — не частный случай, а
неверный ключ: вид формы надо объявлять, а не выводить из счёта групп.

Правки:
1. повреждённая фраза русского README восстанавливается по точному образцу;
2. в `update_numbers.py` у каждой формы появляется явный вид (`prefix`/`bare`),
   последняя группа чисел становится жадной, а восстановление идёт по виду.
"""
from __future__ import annotations

import sys
from pathlib import Path

BROKEN = "собственный 8608605 1585 15867 72167 721 ("
FIXED = "собственный индекс RAGRAF: файлов — 860, узлов — 5 158, рёбер — 67 721 ("

FORMS_OLD_START = "FORMS = ["
FORMS_NEW = '''FORMS = [
    # (файл, образец, язык, вид записи): `bare` — образец начинается с числа,
    # `prefix` — с текста перед числом. Вид объявлен, а не выведен из числа
    # групп: у русской формы групп шесть, но префикс есть (измеренный дефект).
'''

RENDER_OLD = """        groups = match.groups()
        # У русской, немецкой и английской форм первая группа — текст до числа,
        # у испанской, хинди и китайской — само число: восстанавливаем по числу
        # групп (7 у форм с префиксом, 6 у форм без него).
        if len(groups) == 7:
            rebuilt = (groups[0] + pretty(files) + groups[2] + pretty(nodes) + groups[4]
                       + pretty(edges) + groups[6])
        else:
            rebuilt = (pretty(files) + groups[1] + pretty(nodes) + groups[3]
                       + pretty(edges) + groups[5])"""

RENDER_NEW = """        groups = match.groups()
        # Вид записи берётся из объявления формы, а не из числа групп образца:
        # у русской формы групп шесть, но префикс есть — вывод по счёту групп
        # вставил числа дважды (измерено на прогоне этого же инструмента).
        if kind == "prefix":
            rebuilt = pretty(files) + "".join(
                groups[index] + value
                for index, value in ((2, pretty(nodes)), (4, pretty(edges)))
                if index < len(groups)
            )
            rebuilt = groups[0] + rebuilt + (groups[6] if len(groups) > 6 else "")
        else:
            rebuilt = (pretty(files) + groups[1] + pretty(nodes) + groups[3]
                       + pretty(edges) + groups[5])"""


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — каталог stage-i22")
        return 2
    stage = Path(sys.argv[1])
    ru = Path(r"C:\AutoClaw\RAGRAF\community\README.ru.md")
    text = ru.read_text(encoding="utf-8")
    count = text.count(BROKEN)
    if count != 1:
        print(f"ОТКАЗ: повреждённое место найдено {count} раз")
        return 2
    ru.write_bytes(text.replace(BROKEN, FIXED, 1).encode("utf-8"))
    print("починено: фраза о числах в community/README.ru.md")

    tool = stage / "update_numbers.py"
    source = tool.read_text(encoding="utf-8")
    for old, new, what in (
        (FORMS_OLD_START, FORMS_NEW, "объявление форм"),
        (RENDER_OLD, RENDER_NEW, "восстановление строки"),
    ):
        if source.count(old) != 1:
            print(f"ОТКАЗ: {what} — место найдено {source.count(old)} раз")
            return 2
        source = source.replace(old, new, 1)
    tool.write_bytes(source.encode("utf-8"))
    print("правлено: update_numbers.py (вид формы объявлен явно)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
