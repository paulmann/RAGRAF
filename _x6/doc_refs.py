"""CONTRACT-PIN.md: адреса по замеру и включение документа в сверку ссылок.

Документ не был в SCOPE, поэтому его ссылки не проверялись. Документ, чьи
адреса не проверяются, отличается от «адреса верны» только на словах —
включаем в SCOPE и объявляем пары.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# 1. Адреса в самом документе.
doc = ROOT / "docs" / "03_implementation" / "CONTRACT-PIN.md"
text = doc.read_text(encoding="utf-8")
for old, new in (("`src/ragraf/pin.py:104`", "`src/ragraf/pin.py:96`"),
                 ("(`pin.py:88`)", "(`pin.py:86`)"),
                 ("(`pin.py:52`)", "(`pin.py:55`)"),
                 ("`src/ragraf/surface.py:139`", "`src/ragraf/surface.py:134`")):
    assert text.count(old) == 1, (old, text.count(old))
    text = text.replace(old, new, 1)
doc.write_text(text, encoding="utf-8", newline="\n")
print("CONTRACT-PIN.md: адреса по замеру")

# 2. SCOPE: документ сверяется.
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
old = '    "docs/03_implementation/PREFLIGHT.md",\n'
new = '    "docs/03_implementation/PREFLIGHT.md",\n    "docs/03_implementation/CONTRACT-PIN.md",\n'
assert text.count(old) == 1
text = text.replace(old, new, 1)

# 3. Пары: каждая ссылка документа объявлена с объектом.
anchor = "# Ловушка 54 (06.11.2026)"
block = '''# X6 (09.11.2026): пиннинг подписи операций. Каждая ссылка документа
# CONTRACT-PIN.md проверяется попаданием в названный объект.
PAIRS = PAIRS + (
    dict(doc="docs/03_implementation/CONTRACT-PIN.md",
         anchor="Описание берётся из `surface.ops_of`",
         path="src/ragraf/surface.py", marker="def ops_of"),
    dict(doc="docs/03_implementation/CONTRACT-PIN.md",
         anchor="Каноническая форма",
         path="src/ragraf/pin.py", marker="def description"),
    dict(doc="docs/03_implementation/CONTRACT-PIN.md",
         anchor="Хеш — `sha256` от канонической записи",
         path="src/ragraf/pin.py", marker="def canonical"),
    dict(doc="docs/03_implementation/CONTRACT-PIN.md",
         anchor="Обе — в `control.sqlite` корпуса",
         path="src/ragraf/pin.py", marker="PIN_DDL"),
)

'''
assert text.count(anchor) == 1
text = text.replace(anchor, block + anchor, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("check_line_refs: CONTRACT-PIN.md в SCOPE и его пары объявлены")
