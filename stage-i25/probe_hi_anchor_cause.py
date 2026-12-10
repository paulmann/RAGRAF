# -*- coding: utf-8 -*-
"""Замер ложных `md.link-anchor` на хинди-переводе (этап И25).

Линтер `ghagent doc` разбирает якоря своей функцией `ghalib.util.slugify`. Она
оставляет категории L, N и Mn, а знаки категории Mc отбрасывает — к Mc относятся
знаки гласных деванагари («ा» U+093E, «ो» U+094B и другие). GitHub такие знаки
сохраняет, поэтому якоря в файле записаны в точном виде GitHub, а линтер считает
их отсутствующими.

Скрипт показывает по каждому замечанию: заголовок, якорь из оглавления, что
получается у линтера и какие именно символы он выбросил. Это и есть причина
«не PASS» — без правки заголовков под дефект чужого инструмента.

Запуск: python probe_hi_anchor_cause.py <файл README.hi.md>
"""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, r"C:\AutoClaw\github-agent\tools")
import ghalib.util as util  # noqa: E402

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
heads = [l[3:].strip() for l in text.splitlines() if l.startswith("## ")]
anchors = re.findall(r"\]\(#([^)]+)\)", text)


def github_slug(title: str) -> str:
    """Правило GitHub: строчные, пробелы в дефисы, прочее пунктуационное убрано;
    буквы и знаки письма (включая Mc) остаются."""
    out = []
    for ch in title.lower():
        if ch == " ":
            out.append("-")
        elif ch in "-_":
            out.append(ch)
        elif unicodedata.category(ch)[0] in "LNMC":
            out.append(ch)
    return "".join(out)


fake = 0
real = 0
for anchor in anchors:
    title = next((h for h in heads if github_slug(h) == anchor), None)
    lint_slug = util.slugify(title) if title is not None else None
    if title is None:
        real += 1
        print(f"НАСТОЯЩАЯ находка: якорь #{anchor} не соответствует ни одному заголовку")
        continue
    if lint_slug == anchor:
        print(f"совпало с линтером: #{anchor}")
        continue
    fake += 1
    dropped = [
        f"{ch!r} U+{ord(ch):04X} {unicodedata.name(ch, '?')}"
        for ch in title.lower()
        if unicodedata.category(ch) == "Mc"
    ]
    print(f"ЛОЖНОЕ: {title!r}")
    print(f"   якорь в файле и у GitHub: #{anchor}")
    print(f"   у линтера:                #{lint_slug}")
    print(f"   линтер выбросил (категория Mc): {', '.join(dropped) or 'нет'}")
print()
print(f"якорей всего: {len(anchors)}; ложных: {fake}; настоящих: {real}")
