"""Перенос адресов после правок кода + числа навыка, затем синхронизация копий."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, нужно 1")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


patch("docs/03_implementation/STAGES-X1-X6.md", [
    ("| отказ «индекса нет» | `src/ragraf/facade.py:7512` |",
     "| отказ «индекса нет» | `src/ragraf/facade.py:7570` |", "отказ «индекса нет»"),
    ("| инструмент `ragraf_preflight` | `src/ragraf/mcp_server.py:633` |",
     "| инструмент `ragraf_preflight` | `src/ragraf/mcp_server.py:654` |",
     "инструмент preflight"),
    ("| флаг выборки в командной строке | `src/ragraf/cli.py:2593` |",
     "| флаг выборки в командной строке | `src/ragraf/cli.py:2674` |", "флаг --sample"),
    ("| разбор новых операций в командной строке | `src/ragraf/cli.py:993` |",
     "| разбор новых операций в командной строке | `src/ragraf/cli.py:1059` |",
     "разбор contract_pin"),
    ("| инструмент `ragraf_contract_pin_status` | `src/ragraf/mcp_server.py:591` |",
     "| инструмент `ragraf_contract_pin_status` | `src/ragraf/mcp_server.py:612` |",
     "инструмент pin_status"),
    ("| инструмент `ragraf_contract_pin_approve` | `src/ragraf/mcp_server.py:612` |",
     "| инструмент `ragraf_contract_pin_approve` | `src/ragraf/mcp_server.py:633` |",
     "инструмент pin_approve"),
])

patch("AGENTS-TRAPS.md", [
    ("      * прогон проверок (`tools/check_all.py:385`) даёт каждому набору",
     "      * прогон проверок (`tools/check_all.py:388`) даёт каждому набору",
     "строка прогона проверок"),
    ("        (`tools/check_all.py:331-350`), — поэтому корпус в копии опознаётся;",
     "        (`tools/check_all.py:331-355`), — поэтому корпус в копии опознаётся;",
     "диапазон отвода каталога"),
])

patch("docs/skills/ragraf-core/SKILL.md", [
    ("   называли 18, 16 и 21. Действующие числа на 09.11.2026 — **81 инструмент**\n"
     "   и **74 операции** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к",
     "   называли 18, 16 и 21. Действующие числа на 09.11.2026 — **83 инструмента**\n"
     "   и **76 операций** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к",
     "числа навыка"),
])

print("[done]")
