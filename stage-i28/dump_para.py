#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Показать конкретный абзац раздела в нескольких файлах — для разбора расхождений."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure_prose as mp  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--section", type=int, required=True)
    parser.add_argument("--paragraph", type=int, default=0)
    parser.add_argument("--files", nargs="*", default=["README.md"])
    args = parser.parse_args()
    root = Path(args.root)
    for name in args.files:
        path = root / name if (root / name).is_file() else root / "community" / name
        sections = mp.prose_paragraphs(mp.read(path))
        section = sections[args.section - 1]
        indexes = (
            [args.paragraph - 1]
            if args.paragraph
            else range(len(section))
        )
        print(f"=== {name} раздел {args.section}: абзацев {len(section)}")
        for index in indexes:
            if index >= len(section):
                print(f"  п{index + 1}: нет")
                continue
            paragraph = section[index]
            print(f"  п{index + 1} (предложений {mp.sentences_of(paragraph)}): "
                  f"{' '.join(item.strip() for item in paragraph)[:400]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
