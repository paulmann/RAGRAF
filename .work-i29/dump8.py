from pathlib import Path
lines = Path("tests/test_quality_loop.py").read_text(encoding="utf-8").splitlines()
print(len(lines))
for i in range(835,895): print(f"{i+1}\t{lines[i]}")
