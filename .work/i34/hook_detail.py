"""Подробности hook/* в свежей стенограмме: точка, идентификатор обработчика, код."""
from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path

from compression import zstd

path = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(
    (Path(os.path.expanduser("~")) / ".dsh" / "sessions").rglob("session.v4.jsonl.zstd"),
    key=lambda p: p.stat().st_mtime, reverse=True)[0]

raw = zstd.decompress(path.read_bytes()).decode("utf-8", "replace")
print("сеанс:", path.parent.name)
for line in raw.splitlines():
    if '"hook/' not in line:
        continue
    event = json.loads(line)
    data = event.get("data") or {}
    when = datetime.datetime.fromtimestamp(event.get("time", 0) / 1000).strftime("%H:%M:%S")
    print(f"  {when} {event['type']:14} point={data.get('point'):18} "
          f"handler={data.get('handlerId'):26} exit={data.get('exitCode')} "
          f"decision={data.get('decision')} stderr={str(data.get('stderrSummary') or '')[:60]}")
