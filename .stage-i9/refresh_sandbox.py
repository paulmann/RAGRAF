"""Обновить хранилище песочницы из ЖИВОГО `.ragraf` (сверка восстановления).

Проверка восстановления требует, чтобы копия относилась к актуальной ревизии:
сверять rev-0872 с корпусом на 954 файла значило бы показать расхождение,
которое к копии отношения не имеет.
"""

from __future__ import annotations

import pathlib
import shutil
import sys
import time

SOURCE = pathlib.Path(r"C:\AutoClaw\RAGRAF\.ragraf")
SANDBOX = pathlib.Path(r"C:\AutoClaw\RAGRAF-restore-check")


def main() -> int:
    target = SANDBOX / ".ragraf"
    started = time.perf_counter()
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(SOURCE, target)
    elapsed = time.perf_counter() - started
    size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
    files = sum(1 for f in target.rglob("*") if f.is_file())
    print(f"копия .ragraf: {files} файлов, {round(size / 1_048_576, 1)} МБ, "
          f"{round(elapsed, 1)} с")
    return 0


if __name__ == "__main__":
    sys.exit(main())
