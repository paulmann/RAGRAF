import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\INTEGRATION.md")
t = p.read_text(encoding="utf-8")
old = ("`contract_drift` (модули, зависимости, контракты по FQN; у каждого расхождения "
       "— адрес `файл:строка`)")
new = ("`contract_drift` (модули, зависимости, контракты по FQN; `source=manifest` по "
       "умолчанию, `anchors` и `both` читают ещё и якоря в комментариях; у каждого "
       "расхождения — адрес `файл:строка`)")
assert t.count(old) == 1, t.count(old)
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
print("ok")
