"""Сверка ссылок нового документа: пары объявляются по замеру.

Для каждой ссылки `путь:строка` берётся:
  * признак — сама строка целевого файла (или её отличительная часть, если строка
    повторяется);
  * якорь — строка документа, в которой стоит ссылка (строка таблицы = отдельный
    абзац, поэтому якорь однозначен).

Скрипт печатает готовый блок PAIRS и проверяет, что каждый якорь встречается в
документе ровно один раз. Ничего не пишет в check_line_refs.py: вставка — руками,
чтобы блок был прочитан, а не «сгенерирован и забыт».
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
DOC = "docs/03_implementation/STAGES-X1-X6.md"
text = (ROOT / DOC).read_text(encoding="utf-8")
lines = text.split("\n")

REF = re.compile(r"`(src/[\w./-]+\.py|tools/[\w./-]+\.py|tests/[\w./-]+\.py):(\d+)`")

items = []
for number, line in enumerate(lines, start=1):
    for match in REF.finditer(line):
        items.append((number, match.group(1), int(match.group(2))))

print(f"ссылок в документе: {len(items)}")
problems = 0
blocks = []
for doc_line, path, target in items:
    target_lines = (ROOT / path).read_text(encoding="utf-8").split("\n")
    if target < 1 or target > len(target_lines):
        print(f"!! {path}:{target} — за пределами файла")
        problems += 1
        continue
    body = target_lines[target - 1].strip()
    if not body:
        print(f"!! {path}:{target} — пустая строка")
        problems += 1
        continue
    # Признак: строка целиком, если она уникальна; иначе — её начало до скобки.
    hits = sum(1 for item in target_lines if item.strip() == body)
    marker = body if hits == 1 else body[:60]
    marker_count = sum(1 for item in target_lines if marker in item)
    if marker_count != 1:
        print(f"!! {path}:{target} — признак «{marker[:40]}» встречается {marker_count} раз")
        problems += 1
        continue
    # Якорь: строка документа, где стоит ссылка (обрезаем до 90 символов).
    anchor = lines[doc_line - 1].strip()
    if len(anchor) > 90:
        anchor = anchor[:90]
    if text.count(anchor) != 1:
        print(f"!! якорь встречается {text.count(anchor)} раз: {anchor[:60]}")
        problems += 1
        continue
    blocks.append((anchor, path, marker))

print(f"готовых пар: {len(blocks)}, проблем: {problems}\n")
for anchor, path, marker in blocks:
    anchor_esc = anchor.replace('"', '\\"')
    marker_esc = marker.replace('"', '\\"')
    print(f'    dict(doc="{DOC}",\n'
          f'         anchor="{anchor_esc}",\n'
          f'         path="{path}", marker="{marker_esc}"),')
