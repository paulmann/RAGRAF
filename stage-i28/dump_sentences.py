#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Полный текст абзаца и разбивка на предложения — для разбора расхождения."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure_prose as mp  # noqa: E402


def split(text: str) -> list[str]:
    for abbreviation in mp.ABBREVIATIONS:
        text = text.replace(abbreviation, abbreviation.replace(".", "\u2024"))
    parts: list[str] = []
    current = ""
    index = 0
    while index < len(text):
        char = text[index]
        current += char
        enders = []
        if char in ".!?…":
            while index + 1 < len(text) and text[index + 1] in ".!?…":
                index += 1
                current += text[index]
            enders = ["latin"]
        elif char in "。！？":
            enders = ["cjk"]
        elif char in "।॥":
            enders = ["danda"]
        if enders:
            following = text[index + 1] if index + 1 < len(text) else ""
            if enders[0] == "cjk" or following == "" or following.isspace() or following in "*_`\"'»”’)]":
                parts.append(current.strip())
                current = ""
        index += 1
    if current.strip():
        parts.append(current.strip())
    return parts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--section", type=int, required=True)
    parser.add_argument("--paragraph", type=int, required=True)
    parser.add_argument("--files", nargs="*", default=["README.md"])
    args = parser.parse_args()
    root = Path(args.root)
    for name in args.files:
        path = root / name if (root / name).is_file() else root / "community" / name
        sections = mp.prose_paragraphs(mp.read(path))
        paragraph = sections[args.section - 1][args.paragraph - 1]
        text = " ".join(item.strip() for item in paragraph).replace("\u00a0", " ")
        print(f"=== {name} {args.section}/{args.paragraph}: {len(split(text))} предложений")
        for index, sentence in enumerate(split(text), 1):
            print(f"  {index}. {sentence}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
