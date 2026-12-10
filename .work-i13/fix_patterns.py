"""Уточнение двух образцов сверки чисел: регистр и перенос строки.

Измерено прогоном чекера: `сервер отдаёт` в AUTOCLAW_INTEGRATION написано со
строчной буквы посреди фразы, а в AGENTS_SETUP между «подкоманда» и «CLI,»
стоит перенос строки. Образец, не совпавший с текстом, — это молча пропущенная
проверка, поэтому он правится, а не документ.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"

EDITS = [
    ("Pattern = 'Сервер отдаёт \\*\\*(\\d+) инструмент'; Kind = 'tools'",
     "Pattern = 'сервер отдаёт \\*\\*(\\d+) инструмент'; Kind = 'tools'"),
    ("Pattern = '(\\d+) подкоманд\\w* CLI'; Kind = 'subcommands'",
     "Pattern = '(\\d+) подкоманд\\w*\\s+CLI'; Kind = 'subcommands'"),
]


def main() -> int:
    text = CHECKER.read_text(encoding="utf-8")
    for old, new in EDITS:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: образец встречается {count} раз: {old[:60]}")
            return 1
        text = text.replace(old, new)
        print(f"  образец уточнён: {old[:52]}…")
    CHECKER.write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
