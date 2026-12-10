# -*- coding: utf-8 -*-
"""Адреса и якоря X12: DELIVERY-MAP строка 6, gate_release в CONTRACT-PIN."""
import pathlib

DELIVERY_NEW = ("| 6 | Пиннинг подписи операций и корреляция «описание изменилось — вызов упал» | "
                "`contract-pin` (Enterprise) | `contract_pin_status`, `contract_pin_approve`, "
                "`contract_diff` | `src/ragraf/pin.py:599` — состояние набора; хеши — "
                "`src/ragraf/pin.py`; сводка между выпусками; ворота выпуска — "
                "`tools/release/gate_release.py`; весь выпуск — `tools/release/release.py` | "
                "`tests/test_contract_pin.py` (132 проверки) |")
DELIVERY_OLD = ("| 6 | Пиннинг подписи операций и корреляция «описание изменилось — вызов упал» | "
                "`contract-pin` (Enterprise) | `contract_pin_status`, `contract_pin_approve`, "
                "`contract_diff` | `src/ragraf/pin.py:599` — состояние набора; хеши — "
                "`src/ragraf/pin.py`; сводка между выпусками; ворота выпуска — "
                "`tools/release/gate_release.py` | `tests/test_contract_pin.py` (118 проверок) |")

path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
count = text.count(DELIVERY_OLD)
print("якорей DELIVERY-MAP:", count)
if count != 3:
    raise SystemExit(f"ожидалось 3 якоря, найдено {count}")
text = text.replace(DELIVERY_OLD, DELIVERY_NEW)
path.write_text(text, encoding="utf-8", newline="\n")

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
subs = [("`tools/release/gate_release.py:394`)", "`tools/release/gate_release.py:424`)"),
        ("`tools/release/gate_release.py:457`)", "`tools/release/gate_release.py:487`)")]
for old, new in subs:
    count = text.count(old)
    print(old, count)
    if count == 0:
        raise SystemExit(f"якорь не найден: {old}")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
