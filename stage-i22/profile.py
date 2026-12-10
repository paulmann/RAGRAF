# -*- coding: utf-8 -*-
"""Замер структуры: блоки команд и строки таблиц по разделам H2 (без запуска проверки)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

FENCE = re.compile(r"^\s*(```|~~~)")


def profile(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    section = None
    out = []
    current = [0, 0]
    in_fence = False
    for line in lines:
        if line.startswith("## "):
            if section is not None:
                out.append((section, current[0], current[1]))
            section = line[3:].strip()
            current = [0, 0]
            continue
        if section is None:
            continue
        if FENCE.match(line):
            if not in_fence:
                current[0] += 1
            in_fence = not in_fence
            continue
        if line.startswith("|"):
            current[1] += 1
    if section is not None:
        out.append((section, current[0], current[1]))
    return out, lines


def main() -> int:
    left = Path(sys.argv[1])
    right = Path(sys.argv[2])
    a, a_lines = profile(left)
    b, b_lines = profile(right)
    print(f"{left.name}: разделов {len(a)}, H3 {sum(1 for l in a_lines if l.startswith('### '))}")
    print(f"{right.name}: разделов {len(b)}, H3 {sum(1 for l in b_lines if l.startswith('### '))}")
    bad = 0
    for index in range(max(len(a), len(b))):
        x = a[index] if index < len(a) else ("—", -1, -1)
        y = b[index] if index < len(b) else ("—", -1, -1)
        same = (x[1], x[2]) == (y[1], y[2])
        if not same:
            bad += 1
        print(f"{index:2d}: блоков {x[1]:2d}/{y[1]:2d}  строк таблиц {x[2]:3d}/{y[2]:3d}  {x[0][:38]}{'' if same else '   <<< РАСХОЖДЕНИЕ'}")
    print(f"расхождений профиля: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
