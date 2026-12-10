"""Правка образца в тесте: «рёбер» вместо «ребр» (файл — Python с сырыми строками)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TEST = ROOT / "tests/test_quality_loop.py"

OLD = r'([\d ]+?)\s*ребр", readme_text)'
NEW = r'([\d ]+?)\s*р[её]б\w*", readme_text)'


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    count = text.count(OLD)
    print(f"вхождений: {count}")
    if count != 1:
        return 1
    TEST.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print("  tests/test_quality_loop.py: образец исправлен")
    return 0


if __name__ == "__main__":
    sys.exit(main())
