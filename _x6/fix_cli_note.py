"""`--note` уже занят другой подкомандой: пометка к пину получает своё имя.

Найдено запуском `python tools/ragraf.py --json edition`: argparse падает с
conflict на повторной регистрации `--note`, и это ломает ВСЮ командную строку, а
не только новую операцию.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\cli.py")
text = p.read_text(encoding="utf-8")
old = '''    pq.add_argument("--note", default="",
                    help="contract_pin_approve: пометка к пину")
'''
new = '''    pq.add_argument("--pin-note", dest="pin_note", default="",
                    help="contract_pin_approve: пометка к пину "
                         "(имя отличается от --note других подкоманд)")
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
old = '''            note=str(getattr(args, "note", "") or ""),
        )
    if op == "preflight":'''
new = '''            note=str(getattr(args, "pin_note", "") or ""),
        )
    if op == "preflight":'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("cli: --pin-note")
