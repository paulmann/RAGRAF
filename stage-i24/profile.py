"""Профиль README.md по разделам + относительные цели ссылок (этап И24)."""
from __future__ import annotations

import io
import re
import sys

MAIN = r"C:\AutoClaw\RAGRAF\README.md"
LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
FENCE = re.compile(r"^\s*(```|~~~)")


def profile(text: str):
    lines = text.splitlines()
    rows = []
    started = False
    cur = [0, 0]
    in_fence = False
    for line in lines:
        if line.startswith("## "):
            if started:
                rows.append((cur[0], cur[1]))
            started = True
            cur = [0, 0]
            continue
        if not started:
            continue
        if FENCE.match(line):
            if not in_fence:
                cur[0] += 1
            in_fence = not in_fence
            continue
        if line.startswith("|"):
            cur[1] += 1
    if started:
        rows.append((cur[0], cur[1]))
    return rows


def targets(text: str):
    out = []
    for line in text.splitlines():
        for t in LINK.findall(line):
            t = t.strip()
            if t.lower().startswith(("http://", "https://", "mailto:", "#", "ftp://")):
                continue
            out.append(t)
    seen = []
    for t in out:
        if t not in seen:
            seen.append(t)
    return seen


text = io.open(MAIN, encoding="utf-8").read()
heads = [l for l in text.splitlines() if l.startswith("## ")]
rows = profile(text)
print("разделов:", len(heads))
for head, row in zip(heads, rows):
    print(f"  {row[0]:>2} блок(ов) / {row[1]:>3} строк таблиц — {head}")
print("итого блоков:", sum(r[0] for r in rows), "строк таблиц:", sum(r[1] for r in rows))
print("подразделов ###:", sum(1 for l in text.splitlines() if l.startswith("### ")))
print()
print("относительные цели ссылок README.md (уникальные, в порядке появления):")
for t in targets(text):
    print("  ", t)
