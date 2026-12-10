#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер следующего слоя: СТРОКИ ТАБЛИЦ — те же ячейки, а не только их число.

Считает таблицы README.md и каждого перевода, сверяет ячейки по позициям и
печатает расхождения. Ничего не меняет.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)")
SEPARATOR = re.compile(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$")


def tables(text: str) -> list[dict]:
    """Таблицы файла: [(линия первой строки, строки)]; блоки кода пропускаются."""
    out: list[dict] = []
    in_fence = False
    current: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            current = []
            continue
        if in_fence:
            continue
        if line.startswith("|"):
            current.append((number, line.rstrip()))
            continue
        if current:
            out.append({"open": current[0][0], "rows": current})
            current = []
    if current:
        out.append({"open": current[0][0], "rows": current})
    return out


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def main() -> int:
    states = json.loads((ROOT / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))["states"]
    base = tables((ROOT / "README.md").read_text(encoding="utf-8"))
    body = [t for t in base if not SEPARATOR.match(t["rows"][1][1] if len(t["rows"]) > 1 else "")]
    print(f"=== README.md: таблиц {len(base)}, из них с разделителем в второй строке {len(base) - len(body)}")
    total_rows = 0
    for order, table in enumerate(base, 1):
        rows = [row for _, row in table["rows"] if not SEPARATOR.match(row)]
        total_rows += len(rows)
        print(f"  таблица №{order} (строка {table['open']}): строк {len(table['rows'])}, содержательных {len(rows)}, столбцов {max(len(cells(r)) for _, r in table['rows'])}")
    print(f"  содержательных строк всего: {total_rows}")
    for state in states:
        path = ROOT / state["path"]
        other = tables(path.read_text(encoding="utf-8"))
        diff = 0
        digits = 0
        samples: list[str] = []
        for order, (left, right) in enumerate(zip(base, other), 1):
            lrows = [row for _, row in left["rows"] if not SEPARATOR.match(row)]
            rrows = [row for _, row in right["rows"] if not SEPARATOR.match(row)]
            if len(lrows) != len(rrows):
                diff += 1
                samples.append(f"таблица №{order}: строк {len(rrows)} против {len(lrows)}")
                continue
            for lrow, rrow in zip(lrows, rrows):
                lcells, rcells = cells(lrow), cells(rrow)
                if len(lcells) != len(rcells):
                    diff += 1
                    samples.append(f"таблица №{order}: столбцов {len(rcells)} против {len(lcells)}")
                    continue
                for lc, rc in zip(lcells, rcells):
                    if lc == rc:
                        continue
                    if re.fullmatch(r"[\d\s.,×%]+", lc):
                        digits += 1
                        samples.append(f"таблица №{order}: число «{lc}» против «{rc}»")
                    else:
                        diff += 1
                        samples.append(f"таблица №{order}: «{lc[:40]}» против «{rc[:40]}»")
        print(f"--- {state['language']}: таблиц {len(other)}, расхождений по тексту {diff}, по числам {digits}")
        for item in samples[:8]:
            print(f"    {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
