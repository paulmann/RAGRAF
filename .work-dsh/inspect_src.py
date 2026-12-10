import re, sys
from pathlib import Path
p = Path(r".zwork/attachments/7b4d940b-e90a-409f-8ab2-e6fa2d372497/pasted_text_20261103T072206252Z_9029321d.txt")
text = p.read_text(encoding="utf-8")
for i, line in enumerate(text.splitlines(), 1):
    if "assword" in line or "MYSQL_PWD" in line or "Credentials" in line:
        masked = line.replace("NewStrongPassword_2026x", "<SECRET>")
        print(f"{i:4}: {masked!r}")
