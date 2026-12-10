import re
from pathlib import Path
root = Path(r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)\s*([A-Za-z0-9_+-]*)")
files = ["README.md","community/README.ru.md","community/README.de.md","community/README.es.md","community/README.hi.md","community/README.zh.md"]
for f in files:
    t = (root/f).read_text(encoding="utf-8").splitlines()
    blocks=[]; cur=None
    for line in t:
        m = FENCE.match(line)
        if m:
            if cur is None:
                cur = [m.group(2), 0]
            else:
                blocks.append(tuple(cur)); cur=None
        elif cur is not None:
            cur[1]+=1
    langs = {}
    for lang,n in blocks: langs[lang]=langs.get(lang,0)+1
    print(f"{f}: блоков {len(blocks)}, строк внутри {sum(n for _,n in blocks)}, языки {langs}")
