# -*- coding: utf-8 -*-
"""Проба третья: где именно срабатывает образец порчи и почему число не меняется."""
from __future__ import annotations

import re
from pathlib import Path

TARGET = Path(r"C:\AutoClaw\RAGRAF\.ragraf\ragraf-i23-sandbox\community\README.de.md")
text = TARGET.read_text(encoding="utf-8")

matches = list(re.finditer(r"(\d)( Dateien)", text))
print("совпадений образца:", len(matches))
for match in matches[:3]:
    start = max(0, match.start() - 40)
    print("  ...", repr(text[start: match.end() + 20]))

mutated = re.sub(r"(\d)( Dateien)", lambda m: f"{int(m.group(1)) + 1}{m.group(2)}", text, count=1)
print("изменилось:", mutated != text)
if mutated != text:
    index = next(i for i, (a, b) in enumerate(zip(text, mutated)) if a != b)
    print("первое расхождение на позиции", index, repr(text[index - 20: index + 25]),
          "→", repr(mutated[index - 20: index + 25]))
