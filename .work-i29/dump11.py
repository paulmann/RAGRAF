from pathlib import Path
lines = Path("docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8").splitlines()
for i in range(255,340): print(f"{i+1}\t{lines[i]}")
