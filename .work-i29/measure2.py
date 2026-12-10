import re
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
files = ['README.md','community/README.ru.md','community/README.de.md','community/README.es.md','community/README.hi.md','community/README.zh.md']
LINK = re.compile(r'!?\[[^\]\n]*\]\(([^)\n]+)\)')
FENCE = re.compile(r'^\s*(```|~~~)')
HEAD = re.compile(r'^(#{1,6})\s+(.*)$')
REMOTE = ('http://','https://','mailto:','ftp://')
def scan(text):
    ext=[]; anch=[]; img=[]; rel=[]
    infence=False
    for i,line in enumerate(text.splitlines(),1):
        if FENCE.match(line):
            infence = not infence; continue
        if infence: continue
        for m in LINK.finditer(line):
            t=m.group(1).strip()
            isimg = line[max(0,m.start()-1):m.start()] == '!'
            if t.lower().startswith(REMOTE): ext.append((i,t,'img' if isimg else 'link'))
            elif t.startswith('#'): anch.append((i,t,'img' if isimg else 'link'))
            else: rel.append((i,t,'img' if isimg else 'link'))
    return ext,anch,img,rel
for f in files:
    p = root/f
    if not p.is_file(): print(f'MISSING {f}'); continue
    t = p.read_text(encoding='utf-8')
    ext,anch,img,rel = scan(t)
    print(f'--- {f}: ext={len(ext)} anchors={len(anch)} rel={len(rel)}')
    for i,x,k in ext: print(f'   ext {i}: {x}')
    if f=='README.md':
        for i,x,k in anch: print(f'   anc {i}: {x}')
        for i,x,k in rel: print(f'   rel {i}: {x}')
