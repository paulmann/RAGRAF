import re, subprocess
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
pat = re.compile(r'(36\s+провер|проверок\s*36|checks:\s*36|36/0/0|число проверок|37\s+провер)')
skip = {'.ragraf','.staging','.git','node_modules','__pycache__','stage-i17','stage-i18','stage-i19','stage-i20','stage-i21','stage-i22','stage-i24','stage-i25','stage-i26','stage-i28','.work-i13','.work-i14','.work-i15','.work-i27'}
hits=[]
for p in root.rglob('*'):
    if not p.is_file(): continue
    if any(part in skip for part in p.relative_to(root).parts): continue
    if p.suffix.lower() not in {'.md','.py','.ps1','.json','.toml','.yml','.yaml','.cff'}: continue
    try: t = p.read_text(encoding='utf-8', errors='replace')
    except Exception: continue
    for i,line in enumerate(t.splitlines(),1):
        if pat.search(line):
            hits.append((str(p.relative_to(root)), i, line.strip()[:150]))
print(len(hits))
for h in hits: print(f'{h[0]}:{h[1]}: {h[2]}')
