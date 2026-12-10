# -*- coding: utf-8 -*-
"""Сверка таблицы источников с ФИНАЛЬНОЙ головой публикации.

Документ называет голову, на которой таблица пересчитывалась (412aa70). Второй
коммит (9fd578f) изменил только сам документ и checksums, то есть файлы строк
таблицы не трогал. Здесь это проверяется фактом: каждая строка скачивается с
финальной головы и её sha256 сравнивается со столбцом «sha256 в публичном main».

Запуск: python stage-i21/verify_table_at_head.py
"""
from __future__ import annotations

import hashlib
import re
import urllib.error
import urllib.request
from pathlib import Path

REPO = "paulmann/RAGRAF"
HEAD = "9fd578fcfdd0ea60ddd4854d9dbe5409b4b70628"
ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"


def fetch(address: str) -> bytes | None:
    request = urllib.request.Request(
        f"https://raw.githubusercontent.com/{REPO}/{HEAD}/{address}",
        headers={"User-Agent": "ragraf-check"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError:
        return None


rows = []
for line in DOC.read_text(encoding="utf-8").splitlines():
    if not re.match(r"^\|\s*community/\S|^\|\s*scripts/\S", line):
        continue
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    if len(cells) == 6:
        rows.append(cells)

print(f"строк источников: {len(rows)}")
problems = 0
for name, _source, main_hash, tree_hash, same, published in rows:
    body = fetch(published)
    if body is None:
        print(f"  {name}: НЕ СКАЧАЛСЯ")
        problems += 1
        continue
    actual = hashlib.sha256(body).hexdigest()
    ok_main = actual == main_hash
    ok_tree = hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == tree_hash
    if not (ok_main and ok_tree and same == "да"):
        print(f"  {name}: main {ok_main}, дерево {ok_tree}, признак {same!r}")
        problems += 1
print(f"строк, где публикация {HEAD[:12]}… совпала с объявленным хэшем: {len(rows) - problems} из {len(rows)}")
raise SystemExit(1 if problems else 0)
