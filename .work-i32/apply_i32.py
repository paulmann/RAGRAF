#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенос файлов этапа из рабочего каталога в живое дерево (LF, без BOM).

Запуск: python apply_i32.py <пары источник=приёмник> [...]
     или: python apply_i32.py --check <пути в живом дереве>
Пути абсолютные. Перед записью существующего файла делается резервная копия
в C:\\AutoClaw\\RAGRAF-edit-backups\\20261027-i32\\ — правило 0.0: перезапись
сначала имеет копию, потом происходит.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

BACKUPS = Path(r"C:\AutoClaw\RAGRAF-edit-backups\20261027-i32")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def state(path: Path) -> str:
    data = path.read_bytes()
    bom = data[:3] == b"\xef\xbb\xbf"
    crlf = b"\r\n" in data
    return f"{len(data)} байт, BOM={bom}, CRLF={crlf}, sha256={digest(path)[:16]}"


def main(argv: list[str]) -> int:
    if not argv:
        print("укажите пары источник=приёмник или --check <пути>")
        return 2
    if argv[0] == "--check":
        for item in argv[1:]:
            path = Path(item)
            print(f"{path} — {'есть' if path.is_file() else 'НЕТ'}"
                  + (f", {state(path)}" if path.is_file() else ""))
        return 0
    BACKUPS.mkdir(parents=True, exist_ok=True)
    for item in argv:
        source, _, target = item.partition("=")
        src, dst = Path(source), Path(target)
        if not src.is_file():
            print(f"нет источника: {src}")
            return 1
        if dst.is_file():
            copy = BACKUPS / dst.name
            counter = 1
            while copy.exists():
                counter += 1
                copy = BACKUPS / f"{dst.name}.{counter}"
            shutil.copy2(dst, copy)
            print(f"резервная копия: {copy}")
        text = src.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8", newline="\n")
        print(f"{dst} — {state(dst)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
