"""Адреса в QUALITY-CASES.md — по замеру (правка живого файла)."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\QUALITY-CASES.md")
t = p.read_text(encoding="utf-8")
pairs = [
    ("src/ragraf/quality_cases.py:169", "src/ragraf/quality_cases.py:140"),
    ("quality_cases.py:344", "quality_cases.py:374"),
    ("quality_cases.py:521", "quality_cases.py:529"),
    ("src/ragraf/quality_loop.py:186", "src/ragraf/quality_loop.py:210"),
    ("src/ragraf/gate.py:413", "src/ragraf/gate.py:432"),
    ("gate.py:414", "gate.py:413"),
]
for old, new in pairs:
    count = t.count(old)
    if count != 1:
        print(f"!! {count} раз: {old}")
        continue
    t = t.replace(old, new, 1)
    print(f"{old} -> {new}")
p.write_text(t, encoding="utf-8", newline="\n")
