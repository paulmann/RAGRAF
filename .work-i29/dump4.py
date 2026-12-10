from pathlib import Path
lines = Path("README.md").read_text(encoding="utf-8").splitlines()
for i in list(range(1,36)): print(f"{i}\t{lines[i-1]}")
print('...')
for i in range(365,395): print(f"{i}\t{lines[i-1]}")
