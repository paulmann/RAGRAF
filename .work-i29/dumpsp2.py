from pathlib import Path
import re
t = Path("README.md").read_text(encoding="utf-8")
m = re.search(r"865 files,(.{0,3})(.{0,3})191(.{0,3})nodes", t)
print(m.groups())
for g in m.groups():
    print(repr(g), [hex(ord(c)) for c in g])
