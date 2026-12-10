from __future__ import annotations

import pathlib

path = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_quality_loop.py")
text = path.read_text(encoding="utf-8")
old = "                check(len(state.features) == 17,\n"
new = "                check(len(state.features) == 18,\n"
print("count:", text.count(old))
if text.count(old) == 1:
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    print("fixed")
