# -*- coding: utf-8 -*-
"""Догоняющие правки X12: EDITIONS-PRO и DELIVERY-MAP упоминают команду выпуска."""
import pathlib

path = pathlib.Path("docs/03_implementation/EDITIONS-PRO.md")
text = path.read_text(encoding="utf-8")
old = "; подробности — [Пиннинг подписи](CONTRACT-PIN.md)"
new = ("; выпуск одной командой — `tools/release/release.py` (сборка → ворота → "
       "подтверждение пинов → отчёт; имя подтверждающего обязательно), разрешённые "
       "поимённо поломки — `--allow-breaking` с причиной `--break-reason`; "
       "подробности — [Пиннинг подписи](CONTRACT-PIN.md)")
print("EDITIONS-PRO:", text.count(old))
if text.count(old) != 1:
    raise SystemExit("якорь EDITIONS-PRO не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

path = pathlib.Path("docs/03_implementation/DELIVERY-MAP.md")
text = path.read_text(encoding="utf-8")
old = "ворота выпуска — `tools/release/gate_release.py` |"
new = ("ворота выпуска — `tools/release/gate_release.py`; весь выпуск — "
       "`tools/release/release.py` |")
print("DELIVERY-MAP:", text.count(old))
if text.count(old) != 1:
    raise SystemExit("якорь DELIVERY-MAP не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("готово")
