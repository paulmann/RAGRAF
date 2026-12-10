#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вынести собственную резервную копию этапа И31 из дерева проекта.

Правило 0.0 требует копию ДО необратимого действия; гигиена дерева требует,
чтобы копия не лежала рядом с рабочим файлом. Значит: копия переезжает в
каталог резервных копий вне дерева, а равенство байтов проверяется хэшем до
удаления источника. Песочница проверяет сам порядок.

Запуск: python move_backup_i31.py --rehearse | --run
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

SOURCE = Path(r"C:\AutoClaw\RAGRAF\catalog\settings.json.bak-i31-edition")
TARGET_DIR = Path(r"C:\AutoClaw\RAGRAF-edit-backups\20261027-i31")
SANDBOX = Path(r"C:\AutoClaw\RAGRAF-sandbox-i31-move")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def move(source: Path, target_dir: Path) -> int:
    if not source.is_file():
        print(f"нет источника: {source}")
        return 1
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / source.name
    shutil.copy2(source, target)
    if digest(source) != digest(target):
        print("копия не совпала по хэшу — источник оставлен на месте")
        return 1
    source.unlink()
    print(f"копия: {target} (хэш сверен)")
    print(f"источник убран из дерева: {source}")
    return 0


def rehearse() -> int:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    src = SANDBOX / "tree" / "settings.json.bak-test"
    src.parent.mkdir(parents=True)
    src.write_text("состояние\n", encoding="utf-8", newline="\n")
    print("песочница: имитация переезда")
    code = move(src, SANDBOX / "backups")
    problems: list[str] = []
    if code != 0:
        problems.append("переезд вернул ошибку")
    if src.exists():
        problems.append("источник не убран")
    if not (SANDBOX / "backups" / "settings.json.bak-test").is_file():
        problems.append("копия не появилась")
    for problem in problems:
        print(f"  провал: {problem}")
    if problems:
        return 1
    print("песочница: копия появилась, источник убран, хэш сверен — 3 свойства из 3")
    return 0


def main(argv: list[str]) -> int:
    if "--rehearse" in argv:
        return rehearse()
    if "--run" in argv:
        return move(SOURCE, TARGET_DIR)
    print("укажите --rehearse или --run")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
