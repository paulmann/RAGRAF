from pathlib import Path
lines = Path("docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8").splitlines()
for i in range(105,135): print(f"{i+1}\t{lines[i]}")
print("...")
for i in range(400,420): print(f"{i+1}\t{lines[i]}")
