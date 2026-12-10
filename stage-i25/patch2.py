# -*- coding: utf-8 -*-
"""Правка derive_numbers_pattern в apply_i25.py: образец без обратных слэшей.

Причина: у чисел с пробелом внутри («5 165») неленивая группа `[\\d ]+?` может
захватить только «5», а разделителем станет сам пробел — образец совпадёт, но
найдёт (861, 5, 1). Поэтому третья группа ограничивается литералом, который идёт
после неё в тексте, а классы символов записаны без обратных слэшей.
"""
from __future__ import annotations

import io
from pathlib import Path

PATH = Path(__file__).resolve().parent / "apply_i25.py"
text = io.open(PATH, encoding="utf-8").read()

lines = text.split("\n")
start = next(i for i, l in enumerate(lines) if "RAGRAF[^0-9]{0,60}" in l)
end = next(i for i, l in enumerate(lines) if i > start and l.strip() == ")")
print("границы блока:", start, end)

new_block = [
    '        r"(RAGRAF[^0-9]{0,60}?)([0-9][0-9 ]*?)([^0-9]{1,30}?)([0-9][0-9 ]*?)'
    '([^0-9]{1,30}?)([0-9][0-9 ]*?)([^0-9]{1,30}?)[(]",',
    "        line,",
    "    )",
    '    if not match:',
    '        raise SystemExit(f"ОТКАЗ: числа не разобраны в строке: {line[:160]}")',
    "    prefix, n1, sep1, n2, sep2, n3, sep3 = match.groups()",
    "    group = \"([0-9 ]+?)\"",
    "    pattern = (",
    "        re.escape(prefix)",
    "        + group",
    "        + re.escape(sep1)",
    "        + group",
    "        + re.escape(sep2)",
    "        + group",
    "        + re.escape(sep3)",
    "    )",
]
# старый блок начинался строкой с открытием re.search(...) — сохраняем её
head = lines[start - 1]
assert head.strip().startswith("match = re.search("), head
lines[start - 1 : end + 1] = [head] + new_block
text = "\n".join(lines)
io.open(PATH, "w", encoding="utf-8", newline="\n").write(text)
print("записано")
print("\n".join(lines[start - 1 : start + 18]))
