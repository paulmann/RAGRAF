"""Раздел 8.2: кэш описаний надо сбросить перед замером подсадки.

`hashes()` кэшируется по (корень, время правки `facade.py`) — это нужно бою, но
означает, что подменённый `description` в кэш не попадает. Без сброса подсадка
измеряет прежний хеш и выглядит «не пойманной».
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_contract_pin.py")
text = p.read_text(encoding="utf-8")
old = '''    pin_mod.description = without_defaults
    try:
        loose = pin_mod.hash_of(corpus, "alpha")
    finally:
        pin_mod.description = real_desc'''
new = '''    pin_mod.description = without_defaults
    try:
        pin_mod._CACHE.clear()          # кэш описаний: см. комментарий выше
        loose = pin_mod.hash_of(corpus, "alpha")
    finally:
        pin_mod.description = real_desc
        pin_mod._CACHE.clear()'''
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("test_contract_pin: кэш сбрасывается в подсадке")
