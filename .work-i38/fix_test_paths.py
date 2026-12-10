import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_harness_bridge.py")
text = p.read_text(encoding="utf-8")

# В исходнике пути записаны с удвоенными обратными косыми (это строковые литералы).
old = "C:\\\\AutoClaw\\\\RAGRAF"
new = "C:\\\\work\\\\proj"
print("вхождений:", text.count(old))
text = text.replace(old, new)
p.write_text(text, encoding="utf-8")
print("осталось AutoClaw:", text.count("AutoClaw"))
