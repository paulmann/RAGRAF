# -*- coding: utf-8 -*-
"""Проверка опубликованного: адреса отвечают, байты совпадают с деревом."""
from __future__ import annotations

import hashlib
import re
import urllib.error
import urllib.request
from pathlib import Path

REPO = "paulmann/RAGRAF"
HEAD = "9fd578fcfdd0ea60ddd4854d9dbe5409b4b70628"
ROOT = Path(r"C:\AutoClaw\RAGRAF")

ADDRESSES = {
    "assets/social-preview.png": "assets/social-preview.png",
    "tools/check_translations.py": "tools/check_translations.py",
    "README.de.md": "community/README.de.md",
    "README.ru.md": "community/README.ru.md",
    "docs/03_implementation/RELEASE-SOURCES.md": "docs/03_implementation/RELEASE-SOURCES.md",
}


def get(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "ragraf-check"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


problems = 0
for address, local in ADDRESSES.items():
    code, body = get(f"https://raw.githubusercontent.com/{REPO}/{HEAD}/{address}")
    local_bytes = (ROOT / local).read_bytes()
    same = hashlib.sha256(body).hexdigest() == hashlib.sha256(local_bytes).hexdigest()
    print(f"{address}: код {code}, байт {len(body)}, совпадает с деревом = {same}")
    if code != 200 or not same:
        problems += 1

# таблица источников: все строки «да»?
doc = (ROOT / "docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8")
rows = [line for line in doc.splitlines() if re.match(r"^\|\s*community/\S", line)]
yes = sum(1 for line in rows if "| да |" in line)
print(f"строк таблицы источников: {len(rows)}, из них «да»: {yes}")
head_in_doc = HEAD in doc
print(f"документ называет голову {HEAD[:12]}…: {head_in_doc}")
if yes != len(rows) or not head_in_doc:
    problems += 1

print(f"отклонений: {problems}")
raise SystemExit(1 if problems else 0)
