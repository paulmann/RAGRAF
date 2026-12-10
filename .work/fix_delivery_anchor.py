# -*- coding: utf-8 -*-
"""Якорь пары для строки 6 карты поставки объявлен в чекере трижды — правим все."""
import pathlib

old = ("| `src/ragraf/pin.py:248` — наблюдение хеша на вызове; подтверждение — `src/ragraf/pin.py` | "
       "`tests/test_contract_pin.py` (62 проверки) |")
new = ("| `src/ragraf/pin.py:391` — состояние набора; наблюдение хеша — `src/ragraf/pin.py`; "
       "ворота выпуска — `tools/release/gate_release.py` | "
       "`tests/test_contract_pin.py` (87 проверок) |")

path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
print("совпадений:", text.count(old))
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
