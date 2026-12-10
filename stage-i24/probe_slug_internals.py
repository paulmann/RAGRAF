"""Почему slugify линтера теряет знаки деванагари: посимвольный разбор."""
from __future__ import annotations

import sys
import unicodedata

sys.path.insert(0, r"C:\AutoClaw\github-agent\tools")
import ghalib.util as util  # noqa: E402

sample = "यह क्या है और क्यों"
print("строка:", sample)
for ch in sample:
    print(f"  {ch!r} U+{ord(ch):04X} {unicodedata.category(ch)} "
          f"keep={util._anchor_keep(ch)}")
print()
print("strip_inline_markdown:", repr(util.strip_inline_markdown(sample)))
print("lower:", repr(sample.lower()))
print("slugify:", repr(util.slugify(sample)))
print()
print("ожидание (GitHub):", repr(sample.lower().replace(" ", "-")))
