import re
from pathlib import Path
root = Path(r'C:\AutoClaw\RAGRAF')
files = ['README.md','community/README.ru.md','community/README.de.md','community/README.es.md','community/README.hi.md','community/README.zh.md']
num = r'[\d\u00a0 .,]+'
for f in files:
    t=(root/f).read_text(encoding='utf-8')
    for i,line in enumerate(t.splitlines(),1):
        if re.search(r'rev-04|индекс|Index|índice|इंडेक्स|索引|файл', line) and re.search(r'\d', line):
            if re.search(r'(files|узл|Knoten|nodos|नोड|节点|файл)', line):
                print(f'--- {f}:{i}: {line.strip()[:300]}')
