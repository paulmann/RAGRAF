# -*- coding: utf-8 -*-
"""Песочница этапа И21: копия дерева, достаточная для проверки и сборки.

Копируется только то, что читает манифест поставки, плюс обложка. Тяжёлые
служебные каталоги (.ragraf, .venv, .tools, .staging, node_modules, archive,
workspace, harness) не копируются: они не входят в поставку и стоят гигабайты.

Запуск: python stage-i21/sandbox_make.py --dest <каталог>
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

DIRS = ["src", "tools", "tests", "admin", "bench", "docs", "scripts", "examples",
        "community", "assets"]
FILES = ["pyproject.toml", "requirements.txt", "README.md", "LICENSE", "NOTICE",
         "CLA.md", "SUPPORT.md", "package.json", "package-lock.json", ".gitignore",
         ".gitattributes", ".editorconfig"]

# В tools/ и docs/ лежат машино-локальные следы прогонов: их копировать не нужно,
# а часть из них секретоносна (журналы тестов с токеном панели).
SKIP_DIR_NAMES = {"__pycache__", ".pytest_cache", ".ragraf", ".zwork", ".venv"}
SKIP_FILE_SUFFIX = (".pyc", ".bak")
SKIP_FILE_PATTERNS = ("*.bak-*", "*_out.txt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    args = ap.parse_args()
    dest = Path(args.dest)
    if dest.exists():
        print(f"ОТКАЗ: {dest} уже существует — песочница создаётся в пустом месте")
        return 2
    dest.mkdir(parents=True)

    copied = 0
    for name in FILES:
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, dest / name)
            copied += 1

    for name in DIRS:
        source = ROOT / name
        if not source.is_dir():
            continue
        for path in source.rglob("*"):
            relative = path.relative_to(ROOT)
            if set(relative.parts) & SKIP_DIR_NAMES:
                continue
            if not path.is_file():
                continue
            if path.suffix in SKIP_FILE_SUFFIX:
                continue
            if any(path.match(pattern) for pattern in SKIP_FILE_PATTERNS):
                continue
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            copied += 1

    print(f"песочница: {dest}, файлов {copied}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
