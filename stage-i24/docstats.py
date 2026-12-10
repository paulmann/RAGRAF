"""Structural stats for README family (stage I24)."""
#Requires nothing: plain python
import io
import os
import re
import sys

ROOT = r"C:\AutoClaw\RAGRAF"


def stats(p):
    text = io.open(p, encoding="utf-8-sig").read()
    lines = text.split("\n")
    h2 = [l for l in lines if re.match(r"^## ", l)]
    h3 = [l for l in lines if re.match(r"^### ", l)]
    fences = sum(1 for l in lines if l.lstrip().startswith("```"))
    table = sum(1 for l in lines if l.strip().startswith("|"))
    return dict(path=os.path.basename(p), lines=len(lines), h2=len(h2), h3=len(h3),
                fences=fences, table=table, chars=len(text))


def headers(p):
    text = io.open(p, encoding="utf-8-sig").read()
    return [l for l in text.split("\n") if re.match(r"^#{2,3} ", l)]


if __name__ == "__main__":
    files = sys.argv[1:] or ["README.md", "README.ru.md", "community/README.ru.md",
                             "community/README.de.md", "community/README.es.md",
                             "community/README.hi.md", "community/README.zh.md"]
    for rel in files:
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p):
            print("MISSING", rel)
            continue
        print(stats(p))
