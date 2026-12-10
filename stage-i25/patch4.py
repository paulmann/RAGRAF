# -*- coding: utf-8 -*-
"""Правка сообщения в sources_table_i25.py: этап И25 вместо И24.

Строка сообщения — две строки исходника с кириллицей и «ёлочками»; через
командную строку PowerShell они съедаются, поэтому правка сделана скриптом.
"""
from __future__ import annotations

import io
from pathlib import Path

PATH = Path(__file__).resolve().parent / "sources_table_i25.py"
lines = io.open(PATH, encoding="utf-8").read().split("\n")
index = next(i for i, line in enumerate(lines) if "MSK, «" in line)
print("строка", index + 1, ":", lines[index])
lines[index] = ('            f"({now:%Y-%m-%d %H:%M} MSK, «этап И25 — хинди-перевод README '
                'переведён "')
lines[index + 1] = '            "целиком и объявлен полным»),'
io.open(PATH, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
print("стало:", lines[index])
print("     :", lines[index + 1])
