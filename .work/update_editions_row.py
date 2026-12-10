# -*- coding: utf-8 -*-
"""Строка возможности `contract-pin` в карте изданий: X10 добавил контракт инструментов.

Счётчики «30 свойств» там были устаревшими ещё до X10 (в наборе было 62, затем 87);
здесь приводится к замеру.
"""
import pathlib

path = pathlib.Path("docs/03_implementation/EDITIONS-PRO.md")
text = path.read_text(encoding="utf-8")
old = ("| `contract-pin` | enterprise | `shipped` | `src/ragraf/pin.py`: пиннинг подписи операций — "
       "канонический хеш описания (имя, параметры с умолчаниями, ключи ответа) из `surface`, "
       "подтверждение человеком (`contract_pin_approve`), наблюдение на каждом вызове "
       "(`observed_hash` в журнале, догоняющей миграцией) и события в `control.sqlite`: "
       "`pin_mismatch` (оба хеша и возраст пина) и `pin_break` (вызов имени, которого уже нет "
       "в описании, — только после расхождения, со ссылкой на него); состояние — "
       "`contract_pin_status`; инструменты `ragraf_contract_pin_status`, "
       "`ragraf_contract_pin_approve`; проверка `tests/test_contract_pin.py` (30 свойств); "
       "подробности — [Пиннинг подписи](CONTRACT-PIN.md) | — |")
new = ("| `contract-pin` | enterprise | `shipped` | `src/ragraf/pin.py` и `src/ragraf/contract_diff.py`: "
       "пиннинг двух контрактов — операций (имя, параметры с умолчаниями, ключи ответа) и "
       "инструментов MCP (схема входа, пометки безопасности): канонический хеш из `surface`, "
       "подтверждение человеком (`contract_pin_approve`, `kind` = op/tool/all), наблюдение на "
       "каждом вызове (`observed_hash` для операций, запись в журнал для инструментов) и события "
       "в `control.sqlite`: `pin_mismatch` (оба хеша и возраст пина) и `pin_break` (первый "
       "неуспешный вызов после расхождения, со ссылкой на него); состояние набора — "
       "`contract_pin_status` (`none`/`agreed`/`partial`/`diverged`, оно же решает ворота "
       "выпуска), сводка изменений между выпусками — `contract_diff`; инструменты "
       "`ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, `ragraf_contract_diff`; "
       "проверка `tests/test_contract_pin.py` (104 проверки); подробности — "
       "[Пиннинг подписи](CONTRACT-PIN.md) | — |")
count = text.count(old)
print("совпадений:", count)
if count != 1:
    raise SystemExit("строка не найдена ровно один раз: правка остановлена")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("готово")
