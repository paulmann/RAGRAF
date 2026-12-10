from pathlib import Path
lines = Path("tools/check_community_wrapper.py").read_text(encoding="utf-8").splitlines()
for i in range(225,265): print(f"{i+1}\t{lines[i]}")
