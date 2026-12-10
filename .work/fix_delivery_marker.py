# -*- coding: utf-8 -*-
"""Строка 6 теперь ведёт на состояние набора, а не на наблюдение хеша."""
import pathlib

old = ("         anchor='| 6 | Пиннинг подписи операций и корреляция «описание изменилось — вызов упал»")
path = pathlib.Path("tools/check_line_refs.py")
text = path.read_text(encoding="utf-8")
marker_old = "marker='def observe(conn: sqlite3.Connection, op: str, observed: str, *,'),"
marker_new = "marker='def state_payload(current: dict[str, str],'),"
print("маркеров:", text.count(marker_old))
# Меняем только те три объявления, что относятся к строке 6 карты поставки:
# у остальных «observe» есть свои пары (CONTRACT-PIN.md, STAGES-X1-X6.md).
lines = text.splitlines(keepends=True)
for index, line in enumerate(lines):
    if marker_old in line and "def observe" in line:
        previous = lines[index - 1] if index else ""
        if "`src/ragraf/pin.py:391`" in previous:
            lines[index] = line.replace(marker_old, marker_new)
path.write_text("".join(lines), encoding="utf-8", newline="\n")
print("готово, осталось совпадений:", path.read_text(encoding="utf-8").count(marker_new))
