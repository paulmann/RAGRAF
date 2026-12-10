"""Два оставшихся литерала числа возможностей (18 → 19).

`python -c` с кавычками в pwsh ломается на экранировании — правки только файлом.
"""

import pathlib

EDITS = [
    (r"C:\AutoClaw\RAGRAF\tests\test_quality_loop.py",
     "check(len(state.features) == 18,",
     "check(len(state.features) == 19,"),
    (r"C:\AutoClaw\RAGRAF\tests\test_offline_attest.py",
     'check(len(env_payload.get("features") or []) == 18,',
     'check(len(env_payload.get("features") or []) == 19,'),
]

for path, old, new in EDITS:
    p = pathlib.Path(path)
    text = p.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {p.name}: {count} раз: {old[:50]}")
        continue
    p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{p.name}: 18 -> 19")
