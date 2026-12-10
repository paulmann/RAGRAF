import re
from pathlib import Path
root = Path(r"C:\AutoClaw\RAGRAF")
files = ["README.md","community/README.ru.md","community/README.de.md","community/README.es.md","community/README.hi.md","community/README.zh.md"]
key = re.compile(r"(0?865|5.{0,2}191|68.{0,2}311|867|5212|68580)")
for f in files:
    t = (root/f).read_text(encoding="utf-8")
    for i, line in enumerate(t.splitlines(), 1):
        hits = list(key.finditer(line))
        if not hits: continue
        allnums = [(m.group(0), hex(ord(m.group(0)[-1]))) for m in hits]
        frag = line[hits[0].start()-10: hits[-1].end()+120]
        print(f"{f}:{i} {allnums}")
        print("   ", repr(frag))
