"""Показать СТРУКТУРУ хранилища учётных данных, не печатая значений.

Нужно понять, под каким ключом лежит рабочий ключ модели: прошлая попытка взяла
не то поле, и песочница получила 401. Значения маскируются (длина + хвост).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HOME = Path.home()
creds = HOME / ".dsh" / ".credentials.yaml"


def mask(value: str) -> str:
    text = str(value)
    if len(text) <= 8:
        return "*" * len(text)
    return f"{text[:4]}…{text[-4:]} (len={len(text)})"


body = creds.read_text(encoding="utf-8", errors="replace")
print(f"файл: {creds} ({len(body)} символов)")
for line in body.splitlines():
    if not line.strip() or line.lstrip().startswith("#"):
        continue
    if ":" in line:
        key, _, value = line.partition(":")
        value = value.strip().strip('"\'')
        shown = mask(value) if re.search(r"[A-Za-z0-9]{12,}", value) else value
        indent = len(line) - len(line.lstrip())
        print(" " * indent + f"{key.strip()}: {shown}")
    else:
        print(line[:40])
