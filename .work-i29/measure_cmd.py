import re
from pathlib import Path
root = Path(r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)")
files = ["README.md","community/README.ru.md","community/README.de.md","community/README.es.md","community/README.hi.md","community/README.zh.md"]
def blocks(f):
    out=[]; cur=None
    for line in (root/f).read_text(encoding="utf-8").splitlines():
        if FENCE.match(line):
            if cur is None: cur=[]
            else: out.append(cur); cur=None
        elif cur is not None: cur.append(line)
    return out
def split(line):
    s = line.rstrip()
    if s.lstrip().startswith("#"): return ("comment", s.strip())
    m = re.search(r"\s{2,}#", s)
    if m: return ("cmd", s[:m.start()].rstrip())
    m2 = re.search(r"\s#", s)
    if m2: return ("cmd", s[:m2.start()].rstrip())
    return ("cmd", s)
base = blocks("README.md")
print("README: блоков", len(base), "строк", sum(len(b) for b in base))
for f in files[1:]:
    other = blocks(f)
    cmd_diff = 0; comment_diff = 0; cmd_same = 0
    examples=[]
    for b1,b2 in zip(base,other):
        for l1,l2 in zip(b1,b2):
            k1,c1 = split(l1); k2,c2 = split(l2)
            if k1 != k2:
                examples.append(("вид строки разошёлся", l1, l2)); cmd_diff+=1; continue
            if k1=="comment":
                if c1!=c2: comment_diff+=1
            else:
                if c1!=c2:
                    cmd_diff+=1
                    if len(examples)<4: examples.append(("команда", c1, c2))
                else: cmd_same+=1
    print(f"{f}: команд совпало {cmd_same}, разошлось {cmd_diff}; комментариев переведено {comment_diff}")
    for e in examples[:4]: print("   ", e[0], repr(e[1][:80]), "→", repr(e[2][:80]))
