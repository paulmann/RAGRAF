"""Почему 11 замечаний md.link-anchor у README.hi.md: сверка якорей с заголовками."""
from __future__ import annotations

import io
import re
import unicodedata

PATH = r"C:\AutoClaw\RAGRAF\community\README.hi.md"

text = io.open(PATH, encoding="utf-8").read()
lines = text.splitlines()

toc = [(i, l) for i, l in enumerate(lines, 1) if re.search(r"\]\(#[^)]+\)", l) and i < 60]
heads = [(i, l) for i, l in enumerate(lines, 1) if l.startswith("## ")]

anchors = []
for i, line in heads:
    title = line[3:].strip()
    anchor = "#" + title.lower().replace(" ", "-")
    anchors.append((i, title, anchor))

print("заголовки и якорь по правилу «нижний регистр, пробелы в дефисы»:")
for i, title, anchor in anchors:
    in_toc = any(f"]({anchor})" in lines[j - 1] for j, _ in toc)
    print(f"  {i:>3}  {'в оглавлении' if in_toc else 'НЕТ в оглавлении'}  {anchor[:70]}")

print()
print("нормализация заголовков:", {unicodedata.normalize("NFC", t) == t for _, t, _ in anchors})
print("нормализация оглавления:")
for i, line in toc[:6]:
    m = re.search(r"\]\((#[^)]+)\)", line)
    if m:
        anchor = m.group(1)
        print(f"  {i:>3}  NFC={unicodedata.normalize('NFC', anchor) == anchor}  "
              f"NFD={unicodedata.normalize('NFD', anchor) == anchor}  {anchor[:60]}")
