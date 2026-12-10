"""Полные пути вместо коротких имён в документе X4.

Причина: `check_line_refs` считает короткое имя путём от корня и объявляет
`missing_file`; в этом проекте адрес пишется полным путём от корня корпуса.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\QUALITY-CASES.md")
lines = p.read_text(encoding="utf-8").splitlines()
pairs = [
    ("(`quality_cases.py:374`)", "(`src/ragraf/quality_cases.py:374`)"),
    ("(`gate.py:413`)", "(`src/ragraf/gate.py:413`)"),
    ("(`quality_cases.py:529`)", "(`src/ragraf/quality_cases.py:529`)"),
]
changed = 0
for index, line in enumerate(lines):
    for old, new in pairs:
        if old in line:
            lines[index] = line.replace(old, new, 1)
            changed += 1
            print(f"строка {index + 1}: {old} -> {new}")
p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("замен:", changed)
