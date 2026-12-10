"""Восстановление фразы инварианта 11: обрывок от блочной замены.

Измерено чтением: при переписывании пункта 11 старый пятый строкой остался
висеть («при фактически построенном индексе…»), и правило читалось обрывком.
Это тот же класс, что и разошедшийся номер: документ выглядит целым, а смысл
потерян. Правило дописано до конца, размер файла сверен с бюджетом.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "AGENTS.md"

OLD = """11. **Реестр пишется из всех путей, запускающих индексатор** (`src/ragraf/cli.py:302`,
    `src/ragraf/ensure.py:544`, `src/ragraf/admin_server.py:765`, сторож —
    `src/ragraf/watch.py:648`); общая точка записи — `watch.record_index_run`
    (`src/ragraf/watch.py:797`), дальше `catalog.record_run` (`src/ragraf/catalog.py:260`).
    при фактически построенном индексе (см. [`AGENTS-TRAPS.md`](AGENTS-TRAPS.md), ловушка 1)."""

NEW = """11. **Реестр пишется из всех путей, запускающих индексатор** (`src/ragraf/cli.py:302`,
    `src/ragraf/ensure.py:544`, `src/ragraf/admin_server.py:765`, сторож —
    `src/ragraf/watch.py:648`); общая точка записи — `watch.record_index_run`
    (`src/ragraf/watch.py:797`), дальше `catalog.record_run`
    (`src/ragraf/catalog.py:260`). Путь без записи покажет пустую ревизию и нули при
    фактически построенном индексе (см. [`AGENTS-TRAPS.md`](AGENTS-TRAPS.md), ловушка 1)."""


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"ОТКАЗ: пункт встречается {text.count(OLD)} раз")
        return 1
    DOC.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    size = DOC.stat().st_size
    print(f"  AGENTS.md: пункт 11 дописан; {size} байт, запас бюджета {65536 - size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
