# -*- coding: utf-8 -*-
"""Показать спорные строки AGENTS.md и где теперь живут их признаки."""

from __future__ import annotations

from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
MARKS = {
    "src/ragraf/mcp_server.py": ["STATUS_URI", '"name": "ragraf-check"',
                                 "structuredContent"],
    "src/ragraf/indexer.py": ["corpus.scan("],
    "src/ragraf/watch.py": ["corpus.scan("],
}


def main() -> int:
    lines = (LIVE / "AGENTS.md").read_text(encoding="utf-8").splitlines()
    for number in list(range(36, 41)) + list(range(211, 216)):
        print(f"{number + 1}: {lines[number]}")
    print()
    for relative, needles in MARKS.items():
        text = (LIVE / relative).read_text(encoding="utf-8").splitlines()
        for needle in needles:
            hits = [i for i, line in enumerate(text, 1) if needle in line]
            print(f"{relative} :: {needle} -> {hits[:6]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
