from pathlib import Path
lines = Path("docs/00_plan/PLAN-IAM-YOU-GLOBAL-MAP.md").read_text(encoding="utf-8").splitlines()
for i in range(383,395): print(f"{i+1}\t{lines[i]}")
