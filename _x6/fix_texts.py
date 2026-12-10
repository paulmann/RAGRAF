"""Правка строки EDITIONS-PRO («пять enterprise» → «шесть») и CORE в check_all.

`python -c` съедает обратные кавычки и `\m`, поэтому правка отдельным файлом.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

p = ROOT / "docs" / "03_implementation" / "EDITIONS-PRO.md"
text = p.read_text(encoding="utf-8")
old = "в `missing` — пять enterprise."
print("образцов:", text.count(old))
if text.count(old) == 1:
    p.write_text(text.replace(old, "в `missing` — шесть enterprise.", 1),
                 encoding="utf-8", newline="\n")
    print("EDITIONS-PRO: шесть enterprise в missing")

p = ROOT / "tools" / "check_all.py"
text = p.read_text(encoding="utf-8")
old = '    "test_preflight.py",\n'
print("CORE-образцов:", text.count(old))
if text.count(old) == 1 and '"test_contract_pin.py"' not in text:
    p.write_text(text.replace(old, old + '    "test_contract_pin.py",\n', 1),
                 encoding="utf-8", newline="\n")
    print("check_all: test_contract_pin.py в CORE")
