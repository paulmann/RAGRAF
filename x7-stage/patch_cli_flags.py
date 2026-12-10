"""Исправление: `--clear` уже занят (task_set), у каскада свои имена флагов."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
target = ROOT / "src" / "ragraf" / "cli.py"
text = target.read_bytes().decode("utf-8")

pairs = [
    (
        '    pq.add_argument("--clear", action="store_true",\n'
        '                    help="stale_cascade: закрыть пометки после пересчёта")\n',
        '    pq.add_argument("--clear-marks", dest="clear_marks", action="store_true",\n'
        '                    help="stale_cascade: закрыть пометки после пересчёта")\n',
        "флаг закрытия: имя не занято другой подкомандой",
    ),
    (
        '                                   clear=bool(getattr(args, "clear",\n'
        '                                                      False)),\n',
        '                                   clear=bool(getattr(args, "clear_marks",\n'
        '                                                      False)),\n',
        "разбор флага закрытия",
    ),
]

for old, new, label in pairs:
    if text.count(old) != 1:
        print(f"[FAIL] {label}: вхождений {text.count(old)}")
        sys.exit(1)
    text = text.replace(old, new)
    print(f"[ok ] {label}")

target.write_bytes(text.encode("utf-8"))
print("[done]")
