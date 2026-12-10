"""Сверка якорей README.hi.md с алгоритмом линтера github-agent (ghalib.util.slugify)."""
from __future__ import annotations

import io
import re
import sys

sys.path.insert(0, r"C:\AutoClaw\github-agent\tools")
from ghalib.util import slugify  # noqa: E402

PATH = r"C:\AutoClaw\RAGRAF\community\README.hi.md"
LINK = re.compile(r"\]\((#[^)]+)\)")

text = io.open(PATH, encoding="utf-8").read()
lines = text.splitlines()

heads = [(i, l[3:].strip()) for i, l in enumerate(lines, 1) if l.startswith("## ")]
toc = [l for l in lines[:60] if LINK.search(l)]
toc_anchors = [m.group(1) for l in toc for m in [LINK.search(l)]]

print("заголовок -> slugify против якоря оглавления")
for i, title in heads:
    slug = "#" + slugify(title)
    literal = "#" + title.lower().replace(" ", "-")
    in_toc = "есть" if literal in toc_anchors else "НЕТ"
    print(f"{i:>4}  slugify={slug in toc_anchors and 'совпадает' or 'не совпадает':<13}"
          f" literal={in_toc:<4} {slug[:64]!r}")

known = {"#" + slugify(t) for _, t in heads}
extra = [a for a in toc_anchors if a not in known]
print()
print("якорей в оглавлении:", len(toc_anchors), "из них не совпали со slugify:", len(extra))
for a in extra:
    print("   ", a[:70])
