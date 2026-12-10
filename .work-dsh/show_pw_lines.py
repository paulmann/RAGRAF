from pathlib import Path
import os, re
p = Path(os.environ["USERPROFILE"]) / ".pi" / "agent" / "AGENTS.md"
for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
    if "password=" in line or "db_password=" in line:
        print(i, "::", line)
