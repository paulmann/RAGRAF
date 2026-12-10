from pathlib import Path
t = Path("docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8").splitlines()
for i in range(8,16): print(f"{i+1}\t{t[i]}")
print("...")
for i in range(110,128): print(f"{i+1}\t{t[i]}")
rows = [l for l in t if l.startswith("| community/README.")]
print("строк переводов:", len(rows), "признак «да»:", sum(1 for l in rows if "| да |" in l))
