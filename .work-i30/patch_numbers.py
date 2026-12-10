#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Числа собственного индекса в шести файлах — по активной записи ревизии."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
FILES = ["README.md", "community/README.ru.md", "community/README.de.md",
         "community/README.es.md", "community/README.hi.md", "community/README.zh.md"]

OLD_TAIL = ["867", "5 212", "68 580"]
REPLACEMENTS = [
    ("`rev-0411`", "`rev-0415`"),
    ("`rev-0411` от 27.10.2026", "`rev-0415` от 27.10.2026"),
]


def active() -> dict:
    done = subprocess.run([sys.executable, str(LIVE / "tools" / "rev_snapshot.py")],
                          capture_output=True, text=True, encoding="utf-8")
    payload = json.loads(done.stdout.strip().splitlines()[-1])
    if payload.get("status"):
        raise SystemExit(f"ревизия не запечатана: {payload}")
    return payload


def main() -> int:
    apply = "--apply" in sys.argv
    rev = active()
    print(f"активная запись: {rev['rev_id']} — файлов {rev['files']}, узлов {rev['nodes']}, рёбер {rev['edges']}")
    for relative in FILES:
        path = LIVE / relative
        text = path.read_text(encoding="utf-8")
        original = text
        hits = {old: text.count(old) for old in OLD_TAIL}
        for old, new in (("`rev-0411`", f"`{rev['rev_id']}`"),):
            text = text.replace(old, new)
        text = text.replace(OLD_TAIL[0], str(rev["files"]))
        text = text.replace(OLD_TAIL[1], f"{rev['nodes'] // 1000} {rev['nodes'] % 1000:03d}")
        text = text.replace(OLD_TAIL[2], f"{rev['edges'] // 1000} {rev['edges'] % 1000:03d}")
        print(f"{relative}: {hits} -> {rev['rev_id']} / {rev['files']} / {rev['nodes']} / {rev['edges']}; "
              f"изменён {text != original}")
        if apply and text != original:
            path.write_text(text, encoding="utf-8", newline="")
    if not apply:
        print("сухой прогон (--apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
