#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер для объявления: блоки, строки, комментарии, команды по каждому блоку."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)\s*([A-Za-z0-9_+-]*)\s*$")


def blocks(text: str) -> list[dict]:
    out: list[dict] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = FENCE.match(lines[index])
        if not match:
            index += 1
            continue
        marker, language = match.group(1), (match.group(2) or "").lower()
        open_line = index + 1
        body: list[tuple[int, str]] = []
        index += 1
        while index < len(lines):
            close = FENCE.match(lines[index])
            if close and close.group(1) == marker and not close.group(2):
                break
            body.append((index + 1, lines[index]))
            index += 1
        out.append({"order": len(out) + 1, "open": open_line, "language": language, "body": body})
        index += 1
    return out


def split(body: list[tuple[int, str]]) -> tuple[list, list, int]:
    commands, comments, empty = [], [], 0
    pending = ""
    pending_line = 0
    for number, text in body:
        stripped = text.strip()
        if not stripped:
            empty += 1
            continue
        if stripped.startswith("#"):
            comments.append((number, stripped))
            continue
        match = re.search(r"(?:^|\s)#", text)
        piece = (text[: match.start()] if match else text).rstrip()
        if pending:
            piece = pending + " " + piece.strip()
            number = pending_line
        if piece.endswith("\\"):
            pending, pending_line = piece[:-1].rstrip(), number
            continue
        pending = ""
        commands.append((number, piece.strip()))
    if pending:
        commands.append((pending_line, pending.strip()))
    return commands, comments, empty


def profile(path: Path) -> dict:
    found = blocks(path.read_text(encoding="utf-8"))
    result = []
    for block in found:
        commands, comments, empty = split(block["body"])
        result.append({"order": block["order"], "open": block["open"], "language": block["language"],
                       "lines": len(block["body"]), "commands": commands, "comments": comments,
                       "empty": empty})
    return {"blocks": result,
            "lines": sum(len(b["body"]) for b in found),
            "commands": sum(len(b["commands"]) for b in result),
            "comments": sum(len(b["comments"]) for b in result)}


def main() -> int:
    states = json.loads((ROOT / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))["states"]
    files = {"main": ROOT / "README.md"}
    for state in states:
        files[state["language"]] = ROOT / state["path"]
    for name, path in files.items():
        got = profile(path)
        languages = sorted({b["language"] for b in got["blocks"]})
        print(f"\n=== {name}: {path.name}")
        print(f"    блоков {len(got['blocks'])}, строк {got['lines']}, комментариев {got['comments']}, команд {got['commands']}, языки ограждения {languages}")
        for block in got["blocks"]:
            print(f"    блок №{block['order']} (строка {block['open']}, {block['language']}): строк {block['lines']}, команд {len(block['commands'])}, комментариев {len(block['comments'])}, пустых {block['empty']}")
        counts = [len(b["commands"]) for b in got["blocks"]]
        print(f"    команд по блокам: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
