from pathlib import Path
lines = Path("tools/Invoke-ProjectDoctrine.ps1").read_text(encoding="utf-8").splitlines()
start=None
for i,l in enumerate(lines,1):
    if l.startswith("function Test-DocumentedNumbers"): start=i
print("start", start)
for i in range(start-1, start+150): print(f"{i+1}\t{lines[i]}")
