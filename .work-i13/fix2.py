"""Точечные правки после первого прогона проверки ссылок."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    ("AGENTS.md",
     "(`pyproject.toml:7`, `src/ragraf/__init__.py:9`",
     "(`pyproject.toml:99`, `src/ragraf/__init__.py:9`"),
]


def main() -> int:
    for name, old, new in EDITS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {name}: «{old}» встречается {count} раз")
            return 1
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        print(f"  {name}: {old} → {new}")
    size = (ROOT / "AGENTS.md").stat().st_size
    print(f"AGENTS.md: {size} байт, запас бюджета {65536 - size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
