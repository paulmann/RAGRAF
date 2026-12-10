#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Черновой замер этапа И31: что даёт поячеечное сравнение таблиц.

Ничего не объявляет и не проверяет — только считает и печатает.
Запуск: python probe_tables.py <корень дерева>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)")
SEPARATOR = re.compile(r"^\|(?:\s*:?-{2,}:?\s*\|)+\s*$")
NUMBER = re.compile(r"(?<!\d)\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?(?!\d)")


def split_cells(line: str) -> list[str]:
    """Ячейки строки таблицы: `|` внутри обратных кавычек и экранированный не делит."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    out: list[str] = []
    current: list[str] = []
    ticks = 0
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\" and index + 1 < len(body) and body[index + 1] == "|":
            current.append("|")
            index += 2
            continue
        if char == "`":
            ticks += 1
            current.append(char)
            index += 1
            continue
        if char == "|" and ticks % 2 == 0:
            out.append("".join(current).strip())
            current = []
            index += 1
            continue
        current.append(char)
        index += 1
    out.append("".join(current).strip())
    return out


def spans(cell: str) -> list[str]:
    return [item.strip() for item in re.findall(r"`([^`]+)`", cell)]


def links(cell: str) -> list[str]:
    return re.findall(r"\]\(([^)]*)\)", cell)


def numbers(cell: str) -> list[str]:
    stripped = re.sub(r"`[^`]+`", " ", cell)
    return NUMBER.findall(stripped)


def value(token: str) -> float:
    return float(token.replace(" ", "").replace("\u00a0", "").replace(",", "."))


def tokens(cell: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for item in spans(cell):
        out.append(("code", item))
    for item in links(cell):
        out.append(("link", item))
    for item in numbers(cell):
        out.append(("number", repr(value(item))))
    return out


def tables(text: str) -> list[dict]:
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


def main() -> int:
    states = json.loads((ROOT / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))["states"]
    base = tables((ROOT / "README.md").read_text(encoding="utf-8"))
    print(f"README.md: таблиц {len(base)}")
    total_cells = 0
    for order, table in enumerate(base, 1):
        rows = [(n, r) for n, r in table["rows"] if not SEPARATOR.match(r)]
        width = max(len(split_cells(r)) for _, r in rows)
        total_cells += sum(len(split_cells(r)) for _, r in rows)
        print(f"  таблица №{order} (строка {table['open']}): строк {len(rows)}, столбцов {width}")
        for n, r in rows[:40]:
            print(f"     {n}: " + " ~ ".join(f"{c!r}" for c in split_cells(r)))
    print(f"  ячеек всего: {total_cells}")
    for state in states:
        path = ROOT / state["path"]
        other = tables(path.read_text(encoding="utf-8"))
        findings: list[str] = []
        cells_total = 0
        for order, (left, right) in enumerate(zip(base, other), 1):
            lrows = [(n, r) for n, r in left["rows"] if not SEPARATOR.match(r)]
            rrows = [(n, r) for n, r in right["rows"] if not SEPARATOR.match(r)]
            if len(lrows) != len(rrows):
                findings.append(f"таблица №{order}: строк {len(rrows)} против {len(lrows)}")
                continue
            for (lb, lbrow), (rb, rbrow) in zip(lrows, rrows):
                lcells, rcells = split_cells(lbrow), split_cells(rbrow)
                cells_total += len(rcells)
                if len(lcells) != len(rcells):
                    findings.append(f"{state['path']}:{rb}: столбцов {len(rcells)} против {len(lcells)}")
                    continue
                for column, (lc, rc) in enumerate(zip(lcells, rcells), 1):
                    if tokens(lc) != tokens(rc):
                        findings.append(
                            f"{state['path']}:{rb} тб№{order} кол.{column}: {tokens(lc)} против {tokens(rc)} | {lc[:60]!r} ~ {rc[:60]!r}"
                        )
        print(f"--- {state['language']}: таблиц {len(other)}, ячеек {cells_total}, расхождений {len(findings)}")
        for item in findings:
            print(f"    {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
