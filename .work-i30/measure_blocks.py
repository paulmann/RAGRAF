#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер: блоки команд README.md и переводов — что считается командой и как расходится.

Правило разбора объявляется здесь для замера; в боевой проверке оно живёт в
docs/03_implementation/commands.json (см. этап И30).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
MAIN = "README.md"
FENCE = re.compile(r"^\s*(```|~~~)\s*([A-Za-z0-9_+-]*)\s*$")
COMMENT_HASH = re.compile(r"(?:^|\s)#")
BATCH_REM = re.compile(r"^\s*(rem|REM|::)")


def blocks(text: str) -> list[dict]:
    """Блоки ограждения: [(линия открытия, язык, [(строка, текст)])]."""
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
        start = index + 1
        body: list[tuple[int, str]] = []
        index += 1
        while index < len(lines):
            close = FENCE.match(lines[index])
            if close and close.group(1) == marker and not close.group(2):
                break
            body.append((index + 1, lines[index]))
            index += 1
        out.append({"open": start, "language": language, "body": body})
        index += 1
    return out


def classify(line: str, language: str) -> tuple[str, str]:
    """Вид строки: (`empty`, ``) | (`comment`, текст) | (`command`, текст)."""
    stripped = line.strip()
    if not stripped:
        return "empty", ""
    if stripped.startswith("#"):
        return "comment", stripped
    if language in ("batch", "bat", "cmd") and BATCH_REM.match(line):
        return "comment", stripped
    match = COMMENT_HASH.search(line)
    if match:
        return "command", line[: match.start()].rstrip()
    return "command", line.rstrip()


def commands(block: dict) -> list[tuple[int, str]]:
    """Командные строки блока: без комментариев и пустых (с учётом продолжения `\\`)."""
    out: list[tuple[int, str]] = []
    pending = ""
    pending_line = 0
    for number, text in block["body"]:
        kind, value = classify(text, block["language"])
        if kind == "empty":
            continue
        if kind == "comment":
            continue
        piece = value
        if pending:
            piece = pending + " " + piece.strip()
            number = pending_line
        if piece.rstrip().endswith("\\"):
            pending = piece.rstrip()[:-1].rstrip()
            pending_line = number
            continue
        pending = ""
        out.append((number, piece.strip()))
    if pending:
        out.append((pending_line, pending.strip()))
    return out


def main() -> int:
    main_path = ROOT / MAIN
    text = main_path.read_text(encoding="utf-8")
    found = blocks(text)
    nominal = [b for b in found if b["language"] in ("powershell", "pwsh", "bash", "sh", "json", "console", "text", "")]
    print(f"=== {MAIN}: блоков ограждения {len(found)}, из них командных {len(nominal)}")
    for block in found:
        cmds = commands(block)
        print(f"  блок строка {block['open']} язык={block['language']!r}: строк {len(block['body'])}, команд {len(cmds)}")
        for number, value in cmds:
            print(f"      {number}: {value}")
    base_cmds = [(b["open"], c) for b in nominal for c in commands(b)]
    print(f"  всего командных строк: {len(base_cmds)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
