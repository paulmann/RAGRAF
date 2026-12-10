#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Установка файла этапа 13 в живое дерево: копия → `<файл>.new` → os.replace.

Зачем отдельный помощник. Правило проекта (`INDEX-SPEED.md`, §11): содержимое
пишется в `<файл>.new`, проверяется, и только потом заменяет оригинал через
`os.replace`; копия оригинала снимается ДО правки. Ручная правка «на месте»
уже стоила обнулённого `lexvec.py`.

Заодно проверяется гигиена текста до записи, а не после: BOM и CRLF в файлах
кода — дефект (§6 правил машины), и лучше отказать здесь, чем искать это
проверкой потом.

Запуск:
    python _stage13/install.py <источник> <назначение> [--root C:\\AutoClaw\\RAGRAF]
Коды: 0 — установлено (или содержимое совпало), 2 — отказ гигиены.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import time
from pathlib import Path


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Установка файла с копией и os.replace")
    parser.add_argument("src")
    parser.add_argument("dst")
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    parser.add_argument("--backup-dir", default=".work/i13-backup")
    args = parser.parse_args()

    src = Path(args.src)
    dst = Path(args.dst)
    root = Path(args.root)
    data = src.read_bytes()

    bom = data.startswith(b"\xef\xbb\xbf")
    crlf = b"\r\n" in data
    text_like = src.suffix in {".py", ".yaml", ".yml", ".md", ".toml", ".json", ".ps1"}
    if text_like and (bom or crlf):
        print(f"ОТКАЗ ГИГИЕНЫ: {src.name}: BOM={bom} CRLF={crlf} — файл кода обязан быть "
              "UTF-8 без BOM и с LF (§6 правил машины)")
        return 2

    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        before = dst.read_bytes()
        if before == data:
            print(f"без изменений: {dst}")
            return 0
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup_dir = root / args.backup_dir
        backup_dir.mkdir(parents=True, exist_ok=True)
        try:
            rel = dst.relative_to(root)
        except ValueError:
            rel = Path(dst.name)
        backup = backup_dir / f"{rel.as_posix().replace('/', '__')}.{stamp}.bak"
        shutil.copyfile(dst, backup)
        print(f"копия:  {backup}  sha256 {sha256(before)[:16]}")
    else:
        before = b""
        print(f"новый файл: {dst}")

    new_path = dst.with_name(dst.name + ".new")
    new_path.write_bytes(data)
    written = new_path.read_bytes()
    if written != data:
        print("ОТКАЗ: записанное не совпало с источником")
        return 3
    os.replace(new_path, dst)
    print(f"записан: {dst}  {len(data)} байт  sha256 {sha256(written)[:16]}"
          + (f"  (было {len(before)} байт)" if before else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
