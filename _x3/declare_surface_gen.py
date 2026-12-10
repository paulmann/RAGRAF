"""Объявить класс tools/surface_gen.py (X2/X3: инструмент чисел поверхности).

Файл появился на этапе X2 и остался без класса: обход tools/ (check_tools_classes)
называл его «не объявлено», а test_quality_loop — находкой. Класс — рабочая
проверка: на ней стоит и доктрина (DocumentedNumbers), и test_documented_numbers.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\release\manifest.toml")
text = p.read_text(encoding="utf-8")
anchor = '[[tools_classes.manual]]\npath = "tools/keep_cut.py"\n'
block = ('[[tools_classes.manual]]\n'
         'path = "tools/surface_gen.py"\n'
         'class = "working"\n'
         'reason = """Числа поверхности (этап X2, 09.11.2026): сверяет и записывает\n'
         'числа операций, инструментов, подкоманд и возможностей в разметке\n'
         'документов. Гейт вызывает его не импортом, а командой --check из\n'
         'доктрины DocumentedNumbers и tests/test_documented_numbers.py, поэтому\n'
         'достижимость от гейта его не видит, а проверкой он быть не перестаёт."""\n'
         '\n')
assert text.count(anchor) == 1, text.count(anchor)
p.write_text(text.replace(anchor, block + anchor, 1), encoding="utf-8", newline="\n")
print("manifest: класс surface_gen.py объявлен")
