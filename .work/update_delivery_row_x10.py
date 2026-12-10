# -*- coding: utf-8 -*-
"""Строка 6 карты поставки: X10 добавил второй контракт и сводку изменений."""
import pathlib

old_tail = ("| `contract_pin_status`, `contract_pin_approve` | "
            "`src/ragraf/pin.py:391` — состояние набора; наблюдение хеша — `src/ragraf/pin.py`; "
            "ворота выпуска — `tools/release/gate_release.py` | "
            "`tests/test_contract_pin.py` (87 проверок) |")
new_tail = ("| `contract_pin_status`, `contract_pin_approve`, `contract_diff` | "
            "`src/ragraf/pin.py` — состояние набора и хеши; `src/ragraf/contract_diff.py` — "
            "сводка между выпусками; ворота выпуска — `tools/release/gate_release.py` | "
            "`tests/test_contract_pin.py` (106 проверок) |")

edits = [("docs/03_implementation/DELIVERY-MAP.md", 1),
         ("tools/check_line_refs.py", 3)]
for rel, expected in edits:
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    count = text.count(old_tail)
    print(rel, "совпадений:", count)
    if count != expected:
        raise SystemExit(f"{rel}: ожидалось {expected}, правка остановлена")
    path.write_text(text.replace(old_tail, new_tail), encoding="utf-8", newline="\n")
print("готово")
