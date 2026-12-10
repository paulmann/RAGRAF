from __future__ import annotations

import pathlib

path = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_quality_loop.py")
text = path.read_text(encoding="utf-8")
old = '"у enterprise семнадцать возможностей"'
new = '"у enterprise восемнадцать возможностей"'
print("count:", text.count(old))
if text.count(old) == 1:
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    print("fixed")
