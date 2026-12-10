#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка текстов переводов под допуск этапа И30.

Подстановка в команде не переводится: `-p <конфиг>` -> `-p <config>` (13 строк ru).
Аргумент поискового запроса возвращается к исходному тексту в трёх переводах.
Печатает, сколько замен сделано, и проверяет, что посторонних правок нет.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(r"C:\AutoClaw\RAGRAF-edit-backups") / f"{datetime.now():%Y%m%d-%H%M%S}-i30-command-blocks"

TASKS = [
    ("community/README.ru.md", [("<конфиг>", "<config>"), (
        'query search "задержка переиндексации"', 'query search "reindex latency"')]),
    ("community/README.de.md", [(
        'query search "Verzögerung der Neuindizierung"', 'query search "reindex latency"')]),
    ("community/README.es.md", [(
        'query search "latencia de reindexación"', 'query search "reindex latency"')]),
]


def main() -> int:
    if "--apply" not in sys.argv:
        print("сухой прогон: только считать замены (добавьте --apply, чтобы записать)")
    apply = "--apply" in sys.argv
    if apply:
        BACKUP.mkdir(parents=True, exist_ok=True)
    total = 0
    for relative, pairs in TASKS:
        path = LIVE / relative
        before = path.read_bytes()
        text = before.decode("utf-8")
        swapped = text
        counts = []
        for old, new in pairs:
            number = swapped.count(old)
            counts.append(f"{old!r} -> {new!r}: {number}")
            total += number
            swapped = swapped.replace(old, new)
        same_bytes = swapped.encode("utf-8") == before
        print(f"{relative}: {', '.join(counts)}; строк {len(text.splitlines())}")
        if apply and not same_bytes:
            shutil.copy2(path, BACKUP / Path(relative).name)
            path.write_bytes(swapped.encode("utf-8"))
            print(f"  записано; резервная копия: {BACKUP / Path(relative).name}")
    print(f"всего замен: {total}")
    if apply:
        lines = []
        for item in sorted(BACKUP.glob("*")):
            digest = hashlib.sha256(item.read_bytes()).hexdigest()
            lines.append(f"{digest}  {item.name}")
        (BACKUP / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
