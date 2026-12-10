# -*- coding: utf-8 -*-
"""Второй якорь пары «состояние пинов»: в чекере он был объявлен дважды."""
import pathlib

path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
old = "| состояние пинов, расхождения, события | `src/ragraf/pin.py:380` |"
new = "| состояние пинов, расхождения, события | `src/ragraf/pin.py:440` |"
print("совпадений:", text.count(old))
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
