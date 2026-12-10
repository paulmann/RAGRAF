from pathlib import Path
t = Path("README.md").read_text(encoding="utf-8")
import re
m = re.search(r"865 files, (.{7}) nodes and (.{7}) edges", t)
print([hex(ord(c)) for c in m.group(1)], repr(m.group(1)))
print([hex(ord(c)) for c in m.group(2)], repr(m.group(2)))
