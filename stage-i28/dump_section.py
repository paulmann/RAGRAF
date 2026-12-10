#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Показать блоки указанного раздела файла — для разбора расхождений замера."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure_prose as mp  # noqa: E402


def dump(path: Path, section: int) -> None:
    sections, _ = mp.blocks_of(mp.read(path))
    if section - 1 >= len(sections):
        print(f"{path.name}: раздела {section} нет (всего {len(sections)})")
        return
    print(f"=== {path.name} раздел {section}: абзацев {len(sections[section - 1])}")
    for index, paragraph in enumerate(sections[section - 1], 1):
        text = " ".join(item.strip() for item in paragraph)
        print(f"  п{index} (предложений {mp.sentences_of(paragraph)}): {text[:220]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--section", type=int, required=True)
    parser.add_argument("--files", nargs="*", default=["README.md"])
    args = parser.parse_args()
    root = Path(args.root)
    for name in args.files:
        path = root / name if (root / name).is_file() else root / "community" / name
        dump(path, args.section)
    return 0


if __name__ == "__main__":
    sys.exit(main())
