import sys
from pathlib import Path
p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
old = 'usage --agent "RAGRAF Core"'
new = "usage --agent AutoClaw"
if old not in text:
    print("замена не найдена — уже исправлено?"); raise SystemExit(0)
if text.count(old) != 1:
    print("вхождений больше одного — остановлено"); raise SystemExit(1)
p.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("исправлено: имя агента в примере usage -> AutoClaw")
