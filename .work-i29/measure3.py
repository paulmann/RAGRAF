import re
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
files = ['README.md','community/README.ru.md','community/README.de.md','community/README.es.md','community/README.hi.md','community/README.zh.md']
REMOTE = ('http://','https://','mailto:','ftp://')
FENCE = re.compile(r'^\s*(```|~~~)')
HEAD = re.compile(r'^(#{1,6})\s+(.*?)\s*$')

def slug(text):
    # github-slugger: lower, strip html tags, remove punctuation except - and _, spaces->-
    t = re.sub(r'<[^>]+>', '', text)
    t = t.strip().lower()
    out=[]
    for ch in t:
        if ch.isalnum() or ch in '-_':
            out.append(ch)
        elif ch in ' \t':
            out.append('-')
    return ''.join(out)

def headings(text):
    res=[]
    infence=False
    for i,line in enumerate(text.splitlines(),1):
        if FENCE.match(line): infence = not infence; continue
        if infence: continue
        m=HEAD.match(line)
        if m: res.append((i,len(m.group(1)),m.group(2)))
    return res

def scan(text):
    """(строка, цель, вид) — вид: image|link; учитывает вложенность бейджей."""
    out=[]
    infence=False
    for i,line in enumerate(text.splitlines(),1):
        if FENCE.match(line): infence = not infence; continue
        if infence: continue
        # images first: ![alt](target)
        for m in re.finditer(r'!\[([^\]\n]*)\]\(([^)\n]+)\)', line):
            out.append((i, m.group(2).strip(), 'image'))
        # links: [text](target) where text may contain one level of [...] (badge)
        for m in re.finditer(r'(?<!!)\[(?:[^\[\]\n]|\[[^\]\n]*\]\([^)\n]*\))*\]\(([^)\n]+)\)', line):
            out.append((i, m.group(1).strip(), 'link'))
    return out

for f in files:
    t=(root/f).read_text(encoding='utf-8')
    items=scan(t)
    ext=[(i,x,k) for i,x,k in items if x.lower().startswith(REMOTE)]
    img=[(i,x,k) for i,x,k in items if k=='image']
    anc=[(i,x,k) for i,x,k in items if x.startswith('#')]
    rel=[(i,x,k) for i,x,k in items if not x.lower().startswith(REMOTE) and not x.startswith('#')]
    hs=headings(t)
    slugs={slug(x[2]):x for x in hs}
    print(f'--- {f}: external={len(ext)} images={len(img)} anchors={len(anc)} relative={len(rel)} headings={len(hs)}')
    for i,x,k in ext: print(f'   EXT {i} ({k}): {x}')
    for i,x,k in img: print(f'   IMG {i}: {x}')
    bad=[(i,x) for i,x,k in anc if x[1:] not in slugs]
    print(f'   якорей без своего заголовка: {len(bad)}')
    for i,x in bad: print(f'     BAD anc {i}: {x}')
