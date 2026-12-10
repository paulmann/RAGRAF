import pathlib

target = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_all.py")
text = target.read_text(encoding="utf-8")
old = '    "test_provenance.py",\n'
new = ('    "test_provenance.py",\n'
       '    # X3, 09.11.2026: якоря замысла в комментариях (объявление модулей и\n'
       '    # контрактов рядом с кодом). Набор герметичен (песочный корпус в %TEMP%,\n'
       '    # векторы выключены) и проверяет то, ради чего блок 2 затевался: разметка\n'
       '    # проверяема (закрытые ключи, адрес файл:строка), манифест главнее якоря,\n'
       '    # а source=manifest не читает якоря вовсе.\n'
       '    "test_contracts_anchors.py",\n')
assert text.count(old) == 1, text.count(old)
target.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("ok")
