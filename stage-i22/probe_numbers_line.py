# -*- coding: utf-8 -*-
"""Проба: где в ru-README стоит фраза о размерах индекса после правок."""
from __future__ import annotations

from pathlib import Path

RU = Path(r"C:\AutoClaw\RAGRAF\community\README.ru.md")
lines = RU.read_text(encoding="utf-8").splitlines()
for number, line in enumerate(lines, 1):
    if "860" in line or "5 158" in line or "67 721" in line or "узлов" in line:
        print(number, repr(line[:260]))
