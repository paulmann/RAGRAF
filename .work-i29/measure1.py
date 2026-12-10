import re, json, sys
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
files = ['README.md','README.ru.md','README.en.md','README.de.md','README.es.md','README.hi.md','README.zh.md']
files = [f for f in files if (root/f).exists()]
pat_link = re.compile(r'\[([^\]]*)\]\(([^)]*)\)')
pat_img  = re.compile(r'!\[([^\]]*)\]\(([^)]*)\)')
pat_auto = re.compile(r'<(https?://[^>\s]+)>')
for f in files:
    t = (root/f).read_text(encoding='utf-8')
    links = pat_link.findall(t)
    imgs = pat_img.findall(t)
    auto = pat_auto.findall(t)
    ext = [tg for _,tg in links if re.match(r'^(https?:|mailto:|ftp:)', tg)]
    anchor = [tg for _,tg in links if tg.startswith('#')]
    rel = [tg for _,tg in links if not re.match(r'^(https?:|mailto:|ftp:|#)', tg)]
    print(f'{f}: links={len(links)} ext={len(ext)} anchors={len(anchor)} rel={len(rel)} imgs={len(imgs)} autolinks={len(auto)}')
