# -*- coding: utf-8 -*-
"""Ссылка на запись калибровки после второго переноса ветви `themes`.

Ветвь `themes` переехала выше проверки модели (+19 строк), поэтому `INSERT INTO
calibration` в `facade.py` стоит теперь на 6609 (было 6596), а фиксация — на 6612.
Номера замерены чтением кода: строка с INSERT и следующий за вставкой `conn.commit()`.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
DOC = LIVE / "docs" / "AGENTS-context.md"

OLD = "(`src/ragraf/facade.py:6596` — запись в `calibration`, `:6599` — фиксация)"
NEW = "(`src/ragraf/facade.py:6609` — запись в `calibration`, `:6612` — фиксация)"


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"  старое значение: вхождений {text.count(OLD)}")
        if text.count(NEW) == 1:
            print("  новое уже стоит — пропуск")
            return 0
        return 1
    DOC.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print(f"  {OLD} → {NEW}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
