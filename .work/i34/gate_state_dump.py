"""Разбор состояния гейта: сеансы, решения, время — для отчёта и уборки."""
from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
data = json.loads(path.read_text(encoding="utf-8"))
sessions = data.get("sessions") or {}


def stamp(value) -> str:
    try:
        return datetime.datetime.fromtimestamp(float(value)).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return str(value)


print(f"файл: {path} ({path.stat().st_size} Б)")
print(f"сеансов: {len(sessions)}")
for sid, info in sessions.items():
    if not isinstance(info, dict):
        print(f"  {sid}: {info}")
        continue
    when = info.get("opened_at") or info.get("at") or info.get("ts") or 0
    print(f"  {sid:22} {stamp(when)}  cwd={str(info.get('cwd'))[:38]}")
decisions = data.get("decisions") or []
print(f"решений: {len(decisions)}")
for item in decisions[-3:]:
    if isinstance(item, dict):
        print(f"  последнее: {json.dumps(item, ensure_ascii=False)[:180]}")
