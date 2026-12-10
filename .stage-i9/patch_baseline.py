"""Добавить операцию `compact` в базовую линию изданий (функция audit, community).

Зачем правка данных, а не кода: набор операций издания — это `edition_baseline.json`,
и неизвестная операция по умолчанию НЕ разрешается (измерено: `op_compact`
ответил `EditionRefusal: операция «compact» не объявлена в базовой линии изданий`).

Правка ТЕКСТОВАЯ и точечная: дописывается один элемент в массив `operations`
функции `audit`. Полная перезапись через `json.dumps` переформатировала бы весь
файл и спрятала бы правку в диффе на 200 строк.
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\edition_baseline.json")

ANCHOR = '''        "gate",
        "calibrate"
'''

NEW = '''        "gate",
        "calibrate",
        "compact"
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if '"compact"' in text:
        print("уже объявлено: compact есть в базовой линии")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"СТОП: якорь найден {text.count(ANCHOR)} раз, ожидался 1")
        return 1
    text = text.replace(ANCHOR, NEW, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    import json

    data = json.loads(text)  # проверка, что файл остался валидным JSON
    audit = [f for f in data["features"] if f["name"] == "audit"][0]
    print(f"edition_baseline.json обновлён: audit.operations = {len(audit['operations'])} операций")
    return 0


if __name__ == "__main__":
    sys.exit(main())
