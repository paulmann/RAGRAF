from pathlib import Path
lines = Path("tools/Invoke-ProjectDoctrine.ps1").read_text(encoding="utf-8").splitlines()
def show(a,b):
    print(f"=== {a}-{b} ===")
    for i in range(a-1,min(b,len(lines))): print(f"{i+1}\t{lines[i]}")
show(1,60)
show(3100,3230)
