import re
from pathlib import Path
p = Path(r".zwork/attachments/7b4d940b-e90a-409f-8ab2-e6fa2d372497/pasted_text_20261103T072206252Z_9029321d.txt")
text = p.read_text(encoding="utf-8").replace("\r\n", "\n")
for pat, name in [
    (r"\*\*Credentials:\*\*\n```\n[^`]*?```", "credentials"),
    (r"^\$env:MYSQL_PWD = '[^']*'$", "mysqlpwd"),
    (r"^- \*\*Password=.*$", "quickref"),
]:
    hits = re.findall(pat, text, re.M | re.S)
    print(name, len(hits))
i = text.find("- **Password=")
print("context:", repr(text[i-30:i+60]) if i >= 0 else "не найдено")
