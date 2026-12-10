"""Раздел 4 набора: наблюдать ПРЕЖНИЙ хеш, пока пин стоит на изменённом.

Причина ошибки: к этому месту пин уже подтверждён на изменённом описании, а
наблюдался тот же хеш — расхождения не возникало, и `pin_break` (который пишется
только после расхождения) не появлялся.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_contract_pin.py")
text = p.read_text(encoding="utf-8")
old = '        pin_mod.observe(fresh, "alpha", observed_new, root=corpus)'
new = ('        # Наблюдается ПРЕЖНИЙ хеш, а пин стоит на изменённом: только так\n'
       '        # возникает расхождение, без которого pin_break писать нечего.\n'
       '        pin_mod.observe(fresh, "alpha", first["alpha"], root=corpus)')
assert text.count(old) == 1, text.count(old)
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("test_contract_pin: раздел 4 исправлен")
