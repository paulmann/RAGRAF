import re
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
for f in ['README.md','community/README.ru.md','community/README.de.md','community/README.es.md','community/README.hi.md','community/README.zh.md']:
    t=(root/f).read_text(encoding='utf-8')
    for i,line in enumerate(t.splitlines(),1):
        if re.search(r'провер|чекер|checks|checks:', line):
            print(f'{f}:{i}: {line.strip()[:160]}')
