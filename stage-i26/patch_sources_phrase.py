# -*- coding: utf-8 -*-
"""Одна фраза в §1а `RELEASE-SOURCES.md`: «не считается дефектом» → точная причина.

Формулировка «совпадение по числу подразделов при другом составе дефектом не
считается и дефектом не является» повторяет одно и то же дважды и не называет
измеренную ловушку. Замена — ровно один раз, с проверкой числа вхождений.

Запуск: python patch_sources_phrase.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REL = "docs/03_implementation/RELEASE-SOURCES.md"

OLD = (
    "порядке, что в основном документе (проверяется профиль каждого раздела по числу\n"
    "блоков команд и строк таблиц, а не сходство слов, — совпадение по числу\n"
    "подразделов при другом составе дефектом не считается и дефектом не является)."
)
NEW = (
    "порядке, что в основном документе (проверяется профиль каждого раздела по числу\n"
    "блоков команд и строк таблиц, а не сходство слов, — совпадение по числу\n"
    "подразделов при другом составе ничего не доказывает: профиль сверяется по\n"
    "порядку, а не счётом)."
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    path = Path(args.root) / REL
    if not path.is_file():
        print(f"ОТКАЗ: нет {path}")
        return 2
    text = path.read_text(encoding="utf-8")
    hits = text.count(OLD)
    if hits != 1:
        print(f"ОТКАЗ: фраза встречается {hits} раз(а), а должна ровно один")
        return 2
    result = text.replace(OLD, NEW, 1)
    print(f"{REL}: {len(text)} → {len(result)} знаков, замена одна")
    if args.dry:
        print("--- репетиция: файл не записан ---")
        return 0
    path.write_bytes(result.encode("utf-8"))
    print(f"записано: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
