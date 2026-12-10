"""Разбор свежей стенограммы: какие события есть, есть ли hook/* и ошибки загрузки."""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
pattern = (sys.argv[2] if len(sys.argv) > 2 else "hook|plugin|loader|error").lower()

from compression import zstd  # noqa: E402

raw = zstd.decompress(path.read_bytes()).decode("utf-8", "replace")
lines = [ln for ln in raw.splitlines() if ln.strip()]
print(f"файл: {path.name}")
print(f"строк: {len(lines)}")

kinds: collections.Counter[str] = collections.Counter()
hits = []
for line in lines:
    try:
        event = json.loads(line)
    except ValueError:
        continue
    kind = str(event.get("type") or event.get("kind") or "?")
    kinds[kind] += 1
    if pattern in line.lower():
        hits.append((kind, line))

print("\nсостав событий:")
for kind, count in kinds.most_common(30):
    mark = "  << есть hook" if kind.startswith("hook") else ""
    print(f"  {count:5}  {kind}{mark}")

print(f"\nстрок с «{pattern}»: {len(hits)}")
for kind, line in hits[:8]:
    print(f"--- {kind} ---")
    print(line[:900])
    print()
