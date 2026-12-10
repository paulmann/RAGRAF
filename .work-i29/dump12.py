from pathlib import Path
lines = Path("tools/check_bom_crlf.py").read_text(encoding="utf-8").splitlines()
for i in range(183,200): print(f"{i+1}\t{lines[i]}")
