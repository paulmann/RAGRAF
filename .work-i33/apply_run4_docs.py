"""И33: добавить прогон №4 (второй подряд зелёный) в документы."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7-final2"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:160]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel}")


patch("docs/03_implementation/STATE-ISOLATION.md", [
    ("| 3 (после правки набора MCP и паузы перед снимком) | 54 | 0 | 0 | живое состояние не изменено: да |",
     "| 3 (после правки набора MCP и паузы перед снимком) | 54 | 0 | 0 | живое состояние не изменено: да |\n"
     "| 4 (повтор прогона 3 — второй подряд) | 54 | 0 | 0 | живое состояние не изменено: да; 1 568,5 с |"),
])

patch("docs/00_plan/PLAN.md", [
    ("| прогон ядра №3 (приёмка) | 54 наборов, 1477 проверок, провалов 0; живое состояние не изменил ни один набор: да | `run3.log` |",
     "| прогон ядра №3 | 54 набора, 1477 проверок, провалов 0; живое состояние не изменил ни один набор: да | `run3.log` |\n"
     "| прогон ядра №4 (приёмка: второй подряд) | 54 набора, 1477 проверок, провалов 0; живое состояние не изменил ни один набор: да; 1 568,5 с | `run4.log` |"),
])
