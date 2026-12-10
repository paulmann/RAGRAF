# -*- coding: utf-8 -*-
"""Число свойств контура качества: 154 → 153 (замер после этапа И18).

Две проверки контура качества (`перечень объявленных возможностей` и `причина
называет статус`) сведены в одну, потому что живая базовая линия больше не
содержит объявленных возможностей: перечень стал пустым, а причина проверяется
на синтетической базовой линии внутри test_editions. Число берётся замером
(чекер печатает «контура качества: проверок 153»), а не вычитанием.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

TARGETS = [
    (ROOT / "enterprise" / "PRO-TIER.md",
     "`tests/test_quality_loop.py` (154 свойства)",
     "`tests/test_quality_loop.py` (153 свойства)"),
    (ROOT / "enterprise" / "ENTERPRISE-DELIVERY.md",
     "`tests/test_quality_loop.py` (154 свойства)",
     "`tests/test_quality_loop.py` (153 свойства)"),
    (ROOT / "docs" / "03_implementation" / "EDITIONS-PRO.md",
     "python tests\\test_quality_loop.py              # 154 свойства",
     "python tests\\test_quality_loop.py              # 153 свойства"),
]


def main() -> int:
    for path, old, new in TARGETS:
        text = path.read_text(encoding="utf-8", newline="")
        count = text.count(old)
        if count != 1:
            print(f"ОШИБКА: {path.name}: фрагмент встречается {count} раз")
            return 2
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
        print(f"правка: {path.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
