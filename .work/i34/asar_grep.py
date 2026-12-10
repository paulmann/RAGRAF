"""Поиск строки в app.asar без распаковки: печатает окрестности найденных вхождений."""
from __future__ import annotations

import sys
from pathlib import Path

ASAR = Path(sys.argv[1])
NEEDLE = sys.argv[2].encode("utf-8")
CONTEXT = int(sys.argv[3]) if len(sys.argv) > 3 else 400
CHUNK = 8 * 1024 * 1024

hits = 0
carry = b""
offset = 0
with ASAR.open("rb") as fh:
    while True:
        block = fh.read(CHUNK)
        if not block:
            break
        buf = carry + block
        start = 0
        while True:
            idx = buf.find(NEEDLE, start)
            if idx < 0:
                break
            hits += 1
            lo = max(0, idx - CONTEXT)
            hi = min(len(buf), idx + len(NEEDLE) + CONTEXT)
            text = buf[lo:hi].decode("utf-8", "replace")
            print(f"--- вхождение #{hits} (смещение ~{offset + idx - len(carry)}) ---")
            print(text.replace("\x00", "."))
            print()
            start = idx + 1
            if hits >= 12:
                sys.exit(0)
        carry = buf[-len(NEEDLE) * 4 :]
        offset += len(block)

print(f"всего вхождений: {hits}")
