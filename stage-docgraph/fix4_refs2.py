# -*- coding: utf-8 -*-
"""Две ссылки, которые первый прогон пропустил из-за собственной проверки.

Что случилось: `fix4_refs.py` проверял смысл по ПЕРВОМУ числу новой ссылки, а
разбирал его грубо — у диапазона `:533-540` первым выходило 533, где нужной строки
и быть не должно (она внутри диапазона). Поэтому обе пары были названы
«не исправлено» и не записаны, хотя номера верны.

Проверено чтением кода, а не подгонкой:
  * `INSERT INTO calibration` — facade.py:6596, фиксация (`conn.commit()`) — :6599;
  * `return EXIT_UNAVAILABLE` — cli.py:537 и :540, диапазон 533-540 их накрывает.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
DOC = LIVE / "docs" / "AGENTS-context.md"

PAIRS = [
    ("(`src/ragraf/facade.py:6352` — запись в `calibration`, `:6435` — фиксация)",
     "(`src/ragraf/facade.py:6596` — запись в `calibration`, `:6599` — фиксация)"),
    ("(`src/ragraf/cli.py:33`, `:533-536`)", "(`src/ragraf/cli.py:33`, `:533-540`)"),
]


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    for old, new in PAIRS:
        if text.count(new) == 1 and text.count(old) == 0:
            print(f"  уже стоит: {new}")
            continue
        if text.count(old) != 1:
            raise SystemExit(f"вхождений {text.count(old)} (нужно одно): {old[:60]}")
        text = text.replace(old, new, 1)
        print(f"  {old} → {new}")
    DOC.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
