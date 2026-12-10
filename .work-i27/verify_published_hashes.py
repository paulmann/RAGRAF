#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка: хэши файлов community/** в новом коммите равны хэшам живого дерева.

Нужна до записи таблицы: столбец «sha256 в публичном main» обязан быть измерением,
а не копией столбца «в дереве».
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

CLONE = Path(r"C:\AutoClaw\RAGRAF-publish-i27\RAGRAF")
LIVE = Path(r"C:\AutoClaw\RAGRAF")
HEAD = sys.argv[1] if len(sys.argv) > 1 else "HEAD"


def git_bytes(path: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(CLONE), "show", f"{HEAD}:{path}"],
        capture_output=True, check=True,
    ).stdout


def main() -> int:
    files = sorted(path for path in (LIVE / "community").rglob("*") if path.is_file())
    problems = 0
    for path in files:
        relative = path.relative_to(LIVE).as_posix()
        published_relative = relative[len("community/"):]
        live_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        remote_hash = hashlib.sha256(git_bytes(published_relative)).hexdigest()
        mark = "ok " if live_hash == remote_hash else "FAIL"
        if live_hash != remote_hash:
            problems += 1
        print(f"[{mark}] {published_relative}  дерево {live_hash[:12]}…  main {remote_hash[:12]}…")
    print(f"файлов: {len(files)}, расхождений: {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
