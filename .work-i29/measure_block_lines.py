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
def norm(block):
    return [l.rstrip() for l in block if l.strip()]
base = blocks("README.md")
print("README: блоков", len(base))
for f in files[1:]:
    other = blocks(f)
    same=0; diff=[]
    for b1,b2 in zip(base,other):
        n1,n2 = norm(b1), norm(b2)
        if n1==n2: same+=1
        else: diff.append((len(n1),len(n2), [ (a,c) for a,c in zip(n1,n2) if a!=c][:3]))
    print(f"{f}: блоков {len(other)}, полностью совпало {same}, разошлось {len(diff)}")
    for d in diff[:4]:
        print(f"   строк {d[0]}→{d[1]}, первые различия:")
        for a,c in d[2]:
            print(f"     README: {a[:90]!r}")
            print(f"     тут   : {c[:90]!r}")
