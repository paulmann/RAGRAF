# -*- coding: utf-8 -*-
"""Разложить этап 2 по живым документам и раннеру проверок.

Что делает: копирует набор `test_docgraph_extract.py` и объявляет его в группе
`core`; всё остальное — отдельными скриптами (`docs_patch2.py`), чтобы каждая
правка текста проверялась своим якорем.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
STAGE = Path(__file__).resolve().parent
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage2"
CHECK_ONLY = "--check" in sys.argv

CORE_OLD = '''    "test_docgraph_foundation.py",
]'''
CORE_NEW = '''    "test_docgraph_foundation.py",
    # Этап 2 (01.11.2026): извлечение фактов из документов. Набор герметичен
    # (песочный корпус и свой каталог состояния в %TEMP%, поддельный транспорт
    # вместо сети) и закрепляет то, что нельзя увидеть чтением: повторный прогон
    # не делает ни одного платного вызова и оставляет слой побайтово тем же,
    # цитата вне чанка отвергается кодом, смена версии промпта инвалидирует кэш,
    # отказ провайдера на середине не оставляет полузаписанного слоя.
    "test_docgraph_extract.py",
]'''


def main() -> int:
    test = LIVE / "tests" / "test_docgraph_extract.py"
    if CHECK_ONLY:
        print(f"  набор: {'уже есть' if test.exists() else 'новый'} — {test.name}")
    else:
        test.write_text((STAGE / "test_docgraph_extract.py").read_text(encoding="utf-8"),
                        encoding="utf-8", newline="\n")
        print(f"  набор: {test.name} ({test.stat().st_size} б)")

    runner = LIVE / "tools" / "check_all.py"
    text = runner.read_text(encoding="utf-8")
    count = text.count(CORE_OLD)
    if count != 1:
        raise SystemExit(f"check_all.py: якорь встречается {count} раз(а)")
    if CHECK_ONLY:
        print("  раннер: якорь один")
        return 0
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runner, BACKUP / "check_all.py")
    runner.write_text(text.replace(CORE_OLD, CORE_NEW, 1), encoding="utf-8", newline="\n")
    print("  раннер: набор объявлен в группе core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
