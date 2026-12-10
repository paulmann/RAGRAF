# -*- coding: utf-8 -*-
"""Русская фраза о размерах индекса — без согласования падежа с числом.

Почему это не косметика. Русское «860 файлов, 5 158 узла и 67 721 рёбер» — ошибка
согласования: окончание зависит от последних цифр числа (143 → «узла», 158 →
«узлов», 721 → «ребро»). Любая переиндексация меняет числа, а значит и окончания,
и правка «обновить числа» каждый раз оставляет в публичном документе ошибку.
Форма «файлов — N, узлов — M, рёбер — K» верна при любом числе.

Правки: сама фраза в `community/README.ru.md`, образец чисел в генераторе
объявления состояний и образец в инструменте обновления чисел.
"""
from __future__ import annotations

import sys
from pathlib import Path

OLD = "собственный индекс RAGRAF — 860 файлов, 5 158 узла и 67 721 рёбер"
NEW = "собственный индекс RAGRAF: файлов — 860, узлов — 5 158, рёбер — 67 721"

FORM_OLD = r"""        r"(индекс RAGRAF — )([\d ]+?)( файл\w*, )([\d ]+?)( уз\w* и )([\d ]+?)( р[её]б\w*)","""
FORM_NEW = r"""        r"(индекс RAGRAF: файлов — )([\d ]+?)(, узлов — )([\d ]+?)(, рёбер — )([\d ]+?)","""

PATTERN_OLD = '''        "numbers_pattern": (
            "индекс RAGRAF — ([\\\\d ]+?)\\\\s*файл\\\\w*,\\\\s*([\\\\d ]+?)\\\\s*уз(?:ел|л)\\\\w*\\\\s+и\\\\s+"
            "([\\\\d ]+?)\\\\s*р[её]б\\\\w*"
        ),'''
PATTERN_NEW = '''        "numbers_pattern": (
            "индекс RAGRAF: файлов — ([\\\\d ]+?), узлов — ([\\\\d ]+?), рёбер — ([\\\\d ]+?)"
        ),'''


def replace_once(path: Path, old: str, new: str, what: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: {what} в {path.name} — место найдено {count} раз")
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    print(f"правка: {path.name} — {what}")


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — каталог stage-i22")
        return 2
    stage = Path(sys.argv[1])
    replace_once(Path(r"C:\AutoClaw\RAGRAF\community\README.ru.md"), OLD, NEW,
                 "фраза о размерах индекса")
    replace_once(stage / "update_numbers.py", FORM_OLD, FORM_NEW, "образец чисел ru")
    replace_once(stage / "make_translations_json.py", PATTERN_OLD, PATTERN_NEW,
                 "образец чисел ru в объявлении")
    return 0


if __name__ == "__main__":
    sys.exit(main())
