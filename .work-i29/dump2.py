from pathlib import Path
lines = Path("tools/check_prose_profile.py").read_text(encoding="utf-8").splitlines()
print(len(lines))
for i,l in enumerate(lines[:300],1): print(f"{i}\t{l}")
