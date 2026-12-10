# -*- coding: utf-8 -*-
"""Строка 6 карты поставки: та же правка в документе и в якоре пары чекера."""
import pathlib

old = ("| 6 | Пиннинг подписи операций и корреляция «описание изменилось — вызов упал» | "
       "`contract-pin` (Enterprise) | `contract_pin_status`, `contract_pin_approve` | "
       "`src/ragraf/pin.py:248` — наблюдение хеша на вызове; подтверждение — `src/ragraf/pin.py` | "
       "`tests/test_contract_pin.py` (62 проверки) |")
new = ("| 6 | Пиннинг подписи операций и корреляция «описание изменилось — вызов упал» | "
       "`contract-pin` (Enterprise) | `contract_pin_status`, `contract_pin_approve` | "
       "`src/ragraf/pin.py:391` — состояние набора; наблюдение хеша — `src/ragraf/pin.py`; "
       "ворота выпуска — `tools/release/gate_release.py` | "
       "`tests/test_contract_pin.py` (87 проверок) |")

for rel in ("docs/03_implementation/DELIVERY-MAP.md", "tools/check_line_refs.py"):
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    print(rel, text.count(old))
    if text.count(old) != 1:
        raise SystemExit("якорь не найден ровно один раз: правка остановлена")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("готово")
