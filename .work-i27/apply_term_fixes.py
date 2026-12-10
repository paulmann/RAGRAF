#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разовые правки терминов в переводах: одна замена — одно слово, строго по одному совпадению.

Запускается сначала на песочнице (--root песочница), затем на боевом дереве.
Ничего не удаляет и не переписывает целиком: только точная замена подстроки,
с проверкой, что она встречается ровно один раз, и с сохранением LF без BOM.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

EDITS = [
    (
        "community/README.ru.md",
        "пересобрать отставший индекс",
        "пересобрать устаревший индекс",
        "ru: «отставший» называло отставание по времени, а термин stale в остальных "
        "четырёх местах перевода — состояние («устаревшая строка»)",
    ),
    (
        "community/README.de.md",
        "einen zurückgebliebenen Index neu bauen",
        "einen veralteten Index neu bauen",
        "de: «zurückgeblieben» (отставший) против «veraltet» (устаревший) ниже в том же файле",
    ),
    (
        "community/README.es.md",
        "reconstruir el índice atrasado",
        "reconstruir el índice obsoleto",
        "es: «atrasado» (запаздывающий) вместо состояния факта; ниже в файле — «línea atrasada»",
    ),
    (
        "community/README.es.md",
        "no una línea atrasada",
        "no una línea obsoleta",
        "es: то же слово во втором месте — приведено к каноническому состоянию",
    ),
    (
        "community/README.zh.md",
        "重建过期的索引",
        "重建过时的索引",
        "zh: «过期» (истёк срок) и «过时» (устарел) были двумя словами одного термина; "
        "выбрано «过时» — оно годится и для индекса, и для строки текста",
    ),
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)
    problems: list[str] = []
    for relative, old, new, why in EDITS:
        path = root / relative
        if not path.is_file():
            problems.append(f"нет {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        hits = text.count(old)
        if hits != 1:
            problems.append(f"{relative}: подстрока встречается {hits} раз(а), а должна ровно один: {old!r}")
            continue
        print(f"[ok] {relative}: {old!r} -> {new!r}")
        print(f"     почему: {why}")
        if args.dry_run:
            continue
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        return 1
    print(f"замен: {len(EDITS)}, дерево: {root}{' (сухой прогон)' if args.dry_run else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
