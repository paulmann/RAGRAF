import re, unicodedata
from collections import Counter
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
files = ['README.md','community/README.ru.md','community/README.de.md','community/README.es.md','community/README.hi.md','community/README.zh.md']
REMOTE = ('http://','https://','mailto:','ftp://')
FENCE = re.compile(r'^\s*(```|~~~)')
HEAD = re.compile(r'^(#{1,6})\s+(.*?)\s*$')

def slug(text):
    t = re.sub(r'<[^>]+>', '', text).strip().lower()
    out=[]
    for ch in t:
        cat = unicodedata.category(ch)
        if cat[0] in 'LMN' or ch in '-_':
            out.append(ch)
        elif ch in ' \t':
            out.append('-')
    return ''.join(out)

def headings(text):
    res=[]; infence=False
    for i,line in enumerate(text.splitlines(),1):
        if FENCE.match(line): infence = not infence; continue
        if infence: continue
        m=HEAD.match(line)
        if m: res.append((i,len(m.group(1)),m.group(2)))
    return res

def scan(text):
    out=[]; infence=False
    for i,line in enumerate(text.splitlines(),1):
        if FENCE.match(line): infence = not infence; continue
        if infence: continue
        for m in re.finditer(r'!\[([^\]\n]*)\]\(([^)\n]+)\)', line):
            out.append((i, m.group(2).strip(), 'image'))
        for m in re.finditer(r'(?<!!)\[(?:[^\[\]\n]|\[[^\]\n]*\]\([^)\n]*\))*\]\(([^)\n]+)\)', line):
            out.append((i, m.group(1).strip(), 'link'))
    out.sort(key=lambda x: x[0])
    return out

def props(path):
    t=path.read_text(encoding='utf-8')
    items=scan(t)
    ext=[x for x in items if x[1].lower().startswith(REMOTE)]
    img=[x for x in items if x[2]=='image']
    anc=[x for x in items if x[1].startswith('#')]
    hs=headings(t)
    slugmap={}
    for idx,(ln,lvl,txt) in enumerate(hs):
        slugmap.setdefault(slug(txt), idx)
    return dict(ext=ext, img=img, anc=anc, hs=hs, slugmap=slugmap)

base = props(root/'README.md')
base_h = [slug(x[2]) for x in base['hs']]
base_anchor_order = [base['slugmap'].get(a[1][1:]) for a in base['anc']]
print('README: заголовков', len(base_h), 'якорей', len(base['anc']), 'порядок:')
print('  ', base_anchor_order)
print('  внешних', len(base['ext']), 'изображений', len(base['img']))
print('  ext-счётчик:', Counter(x[1] for x in base['ext']))
print('  img-счётчик:', Counter(x[1] for x in base['img']))
for f in files[1:]:
    o = props(root/f)
    print(f'--- {f}')
    me = Counter(x[1] for x in o['ext']); mb = Counter(x[1] for x in base['ext'])
    mi = Counter(x[1] for x in o['img']); mbi = Counter(x[1] for x in base['img'])
    print('  внешних', len(o['ext']), 'изображений', len(o['img']), 'якорей', len(o['anc']), 'заголовков', len(o['hs']))
    print('  недостающих внешних:', dict(mb-me), ' лишних:', dict(me-mb))
    print('  недостающих изображений:', dict(mbi-mi), ' лишних:', dict(mi-mbi))
    order = [o['slugmap'].get(a[1][1:]) for a in o['anc']]
    print('  порядок якорей:', order, 'совпадает:', order==base_anchor_order)
    print('  заголовки:', [slug(x[2]) for x in o['hs']])
