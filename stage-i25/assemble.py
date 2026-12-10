"""Сборка community/README.hi.md из частей и сверка структуры с README.md (этап И25).

Собирает stage-i25/part{1,2,3}.md, приводит переводы строк к LF, пишет
stage-i25/README.hi.md и печатает профиль разделов против основного документа.
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
HERE = Path(__file__).resolve().parent
PARTS = ["part1.md", "part2.md", "part3.md"]
OUT = HERE / "README.hi.md"

LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
FENCE = re.compile(r"^\s*(```|~~~)")
REMOTE = ("http://", "https://", "mailto:", "#", "ftp://")


def profile(lines: list[str]) -> list[tuple[int, int]]:
    rows: list[tuple[int, int]] = []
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


def targets(text: str) -> set[str]:
    out = set()
    for line in text.splitlines():
        for target in LINK.findall(line):
            target = target.strip()
            if target.lower().startswith(REMOTE):
                continue
            out.add(target.split("#", 1)[0].strip())
    return out


def main() -> int:
    chunks = []
    for name in PARTS:
        text = io.open(HERE / name, encoding="utf-8").read()
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        chunks.append(text if text.endswith("\n") else text + "\n")
    body = ""
    for index, chunk in enumerate(chunks):
        if index and not body.endswith("\n\n"):
            body += "\n"
        body += chunk
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(body)

    main_text = io.open(ROOT / "README.md", encoding="utf-8").read()
    main_lines = main_text.splitlines()
    lines = body.split("\n")
    mp = profile(main_lines)
    hp = profile(lines)
    print(f"основной: разделов {len(mp)}, блоков {sum(p[0] for p in mp)}, строк таблиц {sum(p[1] for p in mp)},"
          f" ### {sum(1 for l in main_lines if l.startswith('### '))}")
    print(f"перевод:  разделов {len(hp)}, блоков {sum(p[0] for p in hp)}, строк таблиц {sum(p[1] for p in hp)},"
          f" ### {sum(1 for l in lines if l.startswith('### '))}")
    bad = 0
    for index in range(max(len(mp), len(hp))):
        left = hp[index] if index < len(hp) else None
        right = mp[index] if index < len(mp) else None
        mark = "" if left == right else "   <-- РАСХОЖДЕНИЕ"
        if mark:
            bad += 1
        print(f"  {index + 1:>2}: перевод {left} / основной {right}{mark}")
    required = targets(main_text) - {"README.hi.md"}
    present = targets(body)
    missing = sorted(required - present)
    print(f"ссылки: требуется {len(required)}, отсутствует {len(missing)}: {missing}")
    print(f"строк: {len(lines) - 1}, байт: {len(body.encode('utf-8'))}")
    return 0 if bad == 0 and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
