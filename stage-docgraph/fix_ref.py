# -*- coding: utf-8 -*-
"""Поправить ссылку на строку DDL в AGENTS.md после сдвига номеров в store.py.

Почему отдельным файлом: обратная кавычка внутри `python -c "…"` съедается
PowerShell-ом, и поиск «ровно этого текста» молча не находит ничего (измерено
сейчас же: «вхождений: 0» при видимом совпадении).
"""

from __future__ import annotations

from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BT = chr(96)


def main() -> int:
    path = LIVE / "AGENTS.md"
    text = path.read_text(encoding="utf-8")
    old = "(" + BT + "src/ragraf/store.py:805" + BT + ")"
    new = "(" + BT + "src/ragraf/store.py:821" + BT + ")"
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"вхождений {count}, а должно быть одно: {old}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print("AGENTS.md: ссылка на DDL поправлена (805 -> 821)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
