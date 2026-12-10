"""Уборка синтетических сеансов гейта (`anon-*` с пустым cwd).

Зачем: проверка формы команд вызывала стадии хука и оставляла в
`catalog/gate_state.json` записи `anon-*`. Выполнение ради проверки заменено на
разбор без запуска, а оставшиеся записи надо убрать — иначе состояние гейта
показывает сеансы, которых не было.

Порядок безопасный: сначала печать списка (--dry-run), затем копия файла рядом
(`.bak-...`), затем запись и повторное чтение с подсчётом.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

path = Path(sys.argv[1])
apply_changes = "--apply" in sys.argv

data = json.loads(path.read_text(encoding="utf-8"))
sessions = data.get("sessions") or {}

victims = [sid for sid, info in sessions.items()
           if str(sid).startswith("anon-") and isinstance(info, dict)
           and not str(info.get("cwd") or "").strip()]
print(f"сеансов всего: {len(sessions)}; к уборке: {len(victims)}")
for sid in victims:
    print("  " + sid)
kept = [sid for sid in sessions if sid not in victims]
print(f"останется: {len(kept)} → {', '.join(kept)}")

if not victims:
    raise SystemExit(0)
if not apply_changes:
    print("сухой прогон: ничего не изменено (добавьте --apply)")
    raise SystemExit(0)

backup = path.with_name(path.name + f".bak-{time.strftime('%Y%m%d-%H%M%S')}-i34")
shutil.copy2(path, backup)
print(f"копия: {backup}")

for sid in victims:
    sessions.pop(sid, None)
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8", newline="\n")

again = json.loads(path.read_text(encoding="utf-8"))
left = again.get("sessions") or {}
lost = set(sessions) - set(left)
print(f"после записи сеансов: {len(left)}; исчезло лишнего: {len(lost)}")
print("decisions сохранились:", len(again.get("decisions") or []),
      "| было:", len(data.get("decisions") or []))
