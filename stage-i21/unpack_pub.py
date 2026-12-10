# -*- coding: utf-8 -*-
"""Распаковка опубликованного дерева `main` для пересчёта таблицы источников.

git archive пишет tar, tar распаковывает — так сверяются ФАКТИЧЕСКИЕ байты
публикации, а не клон, в котором лежит ещё и .git.

Запуск: python stage-i21/unpack_pub.py --clone <клон> --dest <каталог>
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clone", required=True)
    ap.add_argument("--dest", required=True)
    args = ap.parse_args()
    clone = Path(args.clone)
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest.parent / (dest.name + ".tar")

    head = subprocess.run(["git", "-C", str(clone), "rev-parse", "origin/main"],
                          capture_output=True, text=True, check=True).stdout.strip()
    print(f"origin/main = {head}")
    subprocess.run(["git", "-C", str(clone), "archive", "--format=tar",
                    "-o", str(archive), "origin/main"], check=True)
    subprocess.run(["tar", "-xf", str(archive), "-C", str(dest)], check=True)
    count = sum(1 for path in dest.rglob("*") if path.is_file())
    print(f"распаковано файлов: {count} в {dest}")
    print(head)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
