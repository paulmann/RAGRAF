# -*- coding: utf-8 -*-
"""Правка: проверка русского заполнителя не применяется к русскому переводу.

Измерено на первом же прогоне: правило сработало на самом файле перевода
(13 строк), хотя `<конфиг>` в русском документе — часть русской команды. Правило
остаётся для переводов на другие языки и пропускается для того, у которого
русский и есть язык; пропуск объявлен наблюдением, а не молчанием.

Запуск: python patch_checker3.py <путь к check_translations.py>
"""
from __future__ import annotations

import sys
from pathlib import Path

OLD = """    expect(
        not placeholder_lines,
        f"{relative}:{placeholder_lines[0] if placeholder_lines else 0}: в примерах команд "
        f"остался русский заполнитель (строк {len(placeholder_lines)})",
    )
"""

NEW = """    if not native_cyrillic:
        expect(
            not placeholder_lines,
            f"{relative}:{placeholder_lines[0] if placeholder_lines else 0}: в примерах команд "
            f"остался русский заполнитель (строк {len(placeholder_lines)})",
        )
"""


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к check_translations.py")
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
