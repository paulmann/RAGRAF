import re
from pathlib import Path
root = Path(r"C:\AutoClaw\RAGRAF")
files = ["README.md","community/README.ru.md","community/README.de.md","community/README.es.md","community/README.hi.md","community/README.zh.md"]
pat = re.compile(r"(rev-04\d\d)")
for f in files:
    t = (root/f).read_text(encoding="utf-8")
    for i, line in enumerate(t.splitlines(), 1):
        for m in pat.finditer(line):
            frag = line[max(0,m.start()-40):m.start()+260]
            print(f"--- {f}:{i} {repr(frag)}")
