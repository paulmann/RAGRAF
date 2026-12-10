# -*- coding: utf-8 -*-
"""Где теперь живут два признака, на которые смотрят пары check_line_refs."""

from __future__ import annotations

from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")


def show(path: str, needle: str, context: int = 2) -> None:
    lines = (LIVE / path).read_text(encoding="utf-8").splitlines()
    hits = [i for i, line in enumerate(lines, 1) if needle in line]
    print(f"{path} :: {needle!r} -> {hits[:6]}")
    for hit in hits[:3]:
        for number in range(max(1, hit - context), min(len(lines), hit + context) + 1):
            print(f"    {number}: {lines[number - 1].strip()[:90]}")
        print()


def main() -> int:
    show("src/ragraf/indexer.py", '"cpg_downgrade"')
    show("src/ragraf/cli.py", "return EXIT_UNAVAILABLE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
