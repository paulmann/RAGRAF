from pathlib import Path
t = Path("docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8").splitlines()
for i in range(355,368): print(f"{i+1}\t{t[i]}")
