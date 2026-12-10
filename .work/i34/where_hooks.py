"""Где именно свежие события hook/*: сеанс, точка, код возврата."""
from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path

from compression import zstd

sessions = Path(os.path.expanduser("~")) / ".dsh" / "sessions"
files = sorted(sessions.rglob("session.v4.jsonl.zstd"), key=lambda p: p.stat().st_mtime, reverse=True)
print(f"стенограмм: {len(files)}; смотрю первые 40")
found = 0
for path in files[:40]:
    raw = zstd.decompress(path.read_bytes()).decode("utf-8", "replace")
    rows = [ln for ln in raw.splitlines() if '"hook/invoked"' in ln or '"hook/result"' in ln]
    if not rows:
        continue
    found += len(rows)
    print(f"\n{path.parent.name}  (mtime {datetime.datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M:%S})")
    for line in rows[-4:]:
        event = json.loads(line)
        data = event.get("data") or {}
        when = datetime.datetime.fromtimestamp(event.get("time", 0) / 1000).strftime("%H:%M:%S")
        print(f"   {when} {event.get('type')} point={data.get('point')} "
              f"exitCode={data.get('exitCode')} decision={data.get('decision')}")

print(f"\nвсего строк hook/* в выборке: {found}")
