# -*- coding: utf-8 -*-
"""Адреса в CONTRACT-PIN.md приведены к замеру после X10."""
import pathlib

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
subs = [
    ("поставки — `facade.py` рядом с модулем (`src/ragraf/pin.py:92`). Пин описывает",
     "поставки — `facade.py` рядом с модулем (`src/ragraf/pin.py:120`). Пин описывает"),
    ("(`src/ragraf/pin.py:86`). Поэтому порядок ключей в литерале ответа и форматирование файла",
     "(`src/ragraf/pin.py:100`). Поэтому порядок ключей в литерале ответа и форматирование файла"),
    ("`src/ragraf/pin.py:391`):",
     "`src/ragraf/pin.py:580`):"),
    ("событие в шум; ключ повтора — пара «расхождение + операция + причина»\n(`src/ragraf/pin.py:310`).",
     "событие в шум; ключ повтора — пара «расхождение + операция + причина»\n(`src/ragraf/pin.py:490`)."),
    ("`tools/release/gate_release.py:355`): `ops_pins.json` из поставки сверяется с",
     "`tools/release/gate_release.py:372`): `ops_pins.json` из поставки сверяется с"),
]
for old, new in subs:
    count = text.count(old)
    print(count, old[:60])
    if count != 1:
        raise SystemExit("правка остановлена: ожидалось одно совпадение")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
