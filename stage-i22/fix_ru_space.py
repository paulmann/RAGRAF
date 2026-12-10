# -*- coding: utf-8 -*-
"""Починка: пробел перед скобкой и жадная последняя группа в образце русских чисел.

Измерено на прогоне: образец `([\\d ]+)` для последнего числа забирал и пробел
после него, а восстановление строки пробел не возвращало — в публичном документе
получилось «67 721(снимок». Последняя группа объявляется как «число, которое
начинается и кончается цифрой», поэтому пробел в неё не попадает.

Правки: текст `community/README.ru.md`, образец в `update_numbers.py`, образец в
генераторе объявления `make_translations_json.py`.
"""
from __future__ import annotations

import sys
from pathlib import Path

RU = Path(r"C:\AutoClaw\RAGRAF\community\README.ru.md")
TEXT_OLD = "рёбер — 67 721(снимок"
TEXT_NEW = "рёбер — 67 721 (снимок"

NUMBER_TAIL = r"(\d[\d ]*\d|\d)"
TOOL_OLD = r'(, рёбер — )([\d ]+)"'
TOOL_NEW = r'(, рёбер — )(\d[\d ]*\d|\d)"'

MAKER_OLD = '"индекс RAGRAF: файлов — ([\\\\d ]+?), узлов — ([\\\\d ]+?), рёбер — ([\\\\d ]+)"'
MAKER_NEW = ('"индекс RAGRAF: файлов — ([\\\\d ]+?), узлов — ([\\\\d ]+?), '
             'рёбер — (\\\\d[\\\\d ]*\\\\d|\\\\d)"')


def patch(path: Path, old: str, new: str, what: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: {what} в {path.name} — место найдено {count} раз "
                         f"(искали {old[:60]!r})")
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    print(f"правка: {path.name} — {what}")


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — каталог stage-i22")
        return 2
    stage = Path(sys.argv[1])
    patch(RU, TEXT_OLD, TEXT_NEW, "пробел перед скобкой")
    patch(stage / "update_numbers.py", TOOL_OLD, TOOL_NEW, "образец последнего числа")
    patch(stage / "make_translations_json.py", MAKER_OLD, MAKER_NEW,
          "образец последнего числа в объявлении")
    return 0


if __name__ == "__main__":
    sys.exit(main())
