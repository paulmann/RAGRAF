# -*- coding: utf-8 -*-
"""Адреса CONTRACT-PIN.md к замеру после X11 (история и шаг версии)."""
import pathlib

subs = [
    ("поставки — `facade.py` рядом с модулем (`src/ragraf/pin.py:120`). Пин описывает",
     "поставки — `facade.py` рядом с модулем (`src/ragraf/pin.py:131`). Пин описывает"),
    ("Каноническая форма (`src/ragraf/pin.py:150`):",
     "Каноническая форма (`src/ragraf/pin.py:160`):"),
    ("(`src/ragraf/pin.py:100`). Поэтому порядок ключей в литерале ответа и форматирование файла",
     "(`src/ragraf/pin.py:111`). Поэтому порядок ключей в литерале ответа и форматирование файла"),
    ("`src/ragraf/pin.py:580`):", "`src/ragraf/pin.py:599`):"),
    ("(`src/ragraf/pin.py:490`). Новое расхождение той же операции снова даёт одну",
     "(`src/ragraf/pin.py:509`). Новое расхождение той же операции снова даёт одну"),
    ("состояние ДО сборки (`check_contract_pin`, `tools/release/gate_release.py:394`):",
     "состояние ДО сборки (`check_contract_pin`, `tools/release/gate_release.py:394`):"),
    ("`tools/release/gate_release.py:374`): `ops_pins.json` из поставки сверяется с",
     "`tools/release/gate_release.py:457`): `ops_pins.json` из поставки сверяется с"),
]

for rel, expected in (("docs/03_implementation/CONTRACT-PIN.md", None),
                      ("tools/check_line_refs.py", None)):
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    for old, new in subs:
        if old == new:
            continue
        count = text.count(old)
        if count:
            print(f"{rel}: {count} × {old[:50]}")
            text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
