# -*- coding: utf-8 -*-
"""Якорь пары «командная строка»: адрес в документе сдвинулся правкой cli.py."""
import pathlib

path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
old = 'anchor="| командная строка | `src/ragraf/cli.py:569`"'
new = 'anchor="| командная строка | `src/ragraf/cli.py:570`"'
print("совпадений:", text.count(old))
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
