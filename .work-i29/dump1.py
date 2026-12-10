from pathlib import Path
p = Path("tools/check_translations.py")
lines = p.read_text(encoding="utf-8").splitlines()
for a,b in [(80,140),(220,270),(330,370),(540,600)]:
    print(f"=== {a}-{b} ===")
    for i in range(a-1, min(b,len(lines))):
        print(f"{i+1}\t{lines[i]}")
