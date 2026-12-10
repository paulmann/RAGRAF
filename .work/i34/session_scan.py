"""Поиск событий hooks/* и ошибок загрузки плагинов в стенограмме сеанса DSH.

Стенограмма лежит как session.v4.jsonl.zstd. Читаем zstd через compression.zstd
(Python 3.14, PEP 784); на 3.13 модуля нет — тогда честно сообщаем, а не угадываем.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
pattern = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None

try:
    from compression import zstd  # type: ignore[import-not-found]
except Exception:  # noqa: BLE001
    print("нет compression.zstd (нужен Python 3.14)")
    raise SystemExit(3)

raw = zstd.decompress(path.read_bytes()).decode("utf-8", "replace")
lines = [ln for ln in raw.splitlines() if ln.strip()]
print(f"строк в стенограмме: {len(lines)}")

kinds: dict[str, int] = {}
shown = 0
for ln in lines:
    try:
        ev = json.loads(ln)
    except Exception:  # noqa: BLE001
        continue
    kind = str(ev.get("kind") or ev.get("type") or ev.get("event") or "?")
    kinds[kind] = kinds.get(kind, 0) + 1
    if pattern and shown < 15:
        text = json.dumps(ev, ensure_ascii=False)
        if pattern.search(text):
            shown += 1
            print(f"--- {kind} ---")
            print(text[:1200])
            print()

print("\n--- состав событий (топ-25) ---")
for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])[:25]:
    print(f"{v:6}  {k}")
