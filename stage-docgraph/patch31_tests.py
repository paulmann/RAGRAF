# -*- coding: utf-8 -*-
"""Объявить набор `test_skill_numbers.py` в группе `core` раннера проверок."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"

OLD = '''    "test_docgraph_ops.py",
]'''

NEW = '''    "test_docgraph_ops.py",
    # Этап 3.1 (01.11.2026): числа навыка сверяются с кодом. Набор появился из
    # измеренного дефекта: навык заявлял «39 операций / 41 инструмент» при 64 и 71,
    # а правило чисел в check_skill_variants.py применялось только к копиям файлов
    # с режимом declared — файлы identical сравнивались лишь побайтово, и копии
    # сходились в неверном числе. Плюс шаблон не видел формы «проверок».
    # Набор работает на песочнице (--root) и подсадками доказывает оба случая.
    "test_skill_numbers.py",
]'''


def main() -> int:
    runner = LIVE / "tools" / "check_all.py"
    text = runner.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"check_all.py: якорь встречается {count} раз(а)")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runner, BACKUP / "check_all.py")
    runner.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  check_all.py: набор объявлен в группе core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
