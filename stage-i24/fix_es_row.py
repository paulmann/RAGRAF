"""Последняя ячейка строки es в §1а: ссылка на EULA больше не нужна (нечего перечислять)."""
from __future__ import annotations

import io
import sys

PATH = r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md"

OLD_TAIL = (
    "| [`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ; состав возможностей по уровням — "
    "[`EULA.md`](https://github.com/paulmann/RAGRAF/blob/main/EULA.md) |"
)
NEW_TAIL = (
    "| [`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ на английском |"
)

text = io.open(PATH, encoding="utf-8", newline="").read()
lines = text.split("\n")
hits = [i for i, line in enumerate(lines) if line.startswith("| `README.es.md` |")]
if len(hits) != 1:
    print(f"ОТКАЗ: строк es в таблице {len(hits)}, ожидалась одна")
    sys.exit(1)
index = hits[0]
if not lines[index].endswith(OLD_TAIL):
    print("ОТКАЗ: конец строки es не тот, что ожидался:")
    print(lines[index][-160:])
    sys.exit(1)
lines[index] = lines[index][: -len(OLD_TAIL)] + NEW_TAIL
io.open(PATH, "w", encoding="utf-8", newline="").write("\n".join(lines))
print("строка es обновлена")
print(lines[index])
