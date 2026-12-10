#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер расхождений блоков команд: README.md против пяти переводов."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
MAIN = "README.md"
STATES = "docs/03_implementation/translations.json"
FENCE = re.compile(r"^\s*(```|~~~)\s*([A-Za-z0-9_+-]*)\s*$")
COMMENT_TAIL = re.compile(r"(?:^|\s)#")


def blocks(text: str) -> list[dict]:
    out: list[dict] = []
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = FENCE.match(lines[index])
        if not match:
            index += 1
            continue
        marker = match.group(1)
        language = (match.group(2) or "").lower()
        order = len(out) + 1
        body: list[tuple[int, str]] = []
        index += 1
        while index < len(lines):
            close = FENCE.match(lines[index])
            if close and close.group(1) == marker and not close.group(2):
                break
            body.append((index + 1, lines[index]))
            index += 1
        out.append({"order": order, "open": index, "language": language, "body": body})
        index += 1
    return out


def commands(block: dict) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    pending = ""
    pending_line = 0
    for number, text in block["body"]:
        stripped = text.strip()
        if not stripped or stripped.startswith("#"):
            continue
        piece = stripped
        if pending:
            piece = pending + " " + piece
            number = pending_line
        if piece.endswith("\\"):
            pending = piece[:-1].rstrip()
            pending_line = number
            continue
        pending = ""
        out.append((number, piece))
    if pending:
        out.append((pending_line, pending))
    return out


def raw_command(line: str) -> str:
    match = COMMENT_TAIL.search(line)
    return line[: match.start()].rstrip() if match else line.rstrip()


def profile(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    found = blocks(text)
    result = []
    for block in found:
        cmds = [(number, raw_command(value)) for number, value in commands(block)]
        result.append({"order": block["order"], "open": block["open"], "language": block["language"],
                       "lines": len(block["body"]), "commands": cmds})
    return {"path": path, "blocks": result,
            "total_commands": sum(len(b["commands"]) for b in result),
            "total_lines": sum(b["lines"] for b in result)}


def main() -> int:
    base = profile(ROOT / MAIN)
    print(f"=== {MAIN}: блоков {len(base['blocks'])}, строк {base['total_lines']}, команд {base['total_commands']}")
    states = json.loads((ROOT / STATES).read_text(encoding="utf-8"))["states"]
    total = 0
    for state in states:
        language = state["language"]
        path = ROOT / state["path"]
        other = profile(path)
        diff = []
        for left, right in zip(base["blocks"], other["blocks"]):
            for (ln, lc), (rn, rc) in zip(left["commands"], right["commands"]):
                if lc != rc:
                    diff.append((left["order"], ln, lc, rn, rc))
            if len(left["commands"]) != len(right["commands"]):
                diff.append((left["order"], 0, f"в README команд {len(left['commands'])}",
                             left["open"], f"в переводе {len(right['commands'])}"))
        print(f"\n--- {language}: {state['path']}")
        print(f"    блоков {len(other['blocks'])}, строк {other['total_lines']}, команд {other['total_commands']}, расхождений {len(diff)}")
        for order, ln, lc, rn, rc in diff:
            print(f"    блок {order}:")
            print(f"      README  стр.{ln}: {lc}")
            print(f"      перевод стр.{rn}: {rc}")
        total += len(diff)
    print(f"\nвсего расхождений: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
