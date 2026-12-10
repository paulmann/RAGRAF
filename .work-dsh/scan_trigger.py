import re, sys
from pathlib import Path
# Приближение триггера гварда (§9.2): учётное слово, затем =/:, затем значение без пробела.
PAT = re.compile(r"(?i)\b(token|secret|password|passwd|apikey|api_key|authorization|credential|client_secret|private_key|access_token|session_token)[^=:]{0,24}[:=](\S)", re.M)
for path in sys.argv[1:]:
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    hits = []
    for i, line in enumerate(lines, 1):
        m = PAT.search(line)
        if m:
            shown = (line[:70] + "…") if len(line) > 70 else line
            shown = re.sub(r"(NewStrongPassword_2026x)", "<SECRET>", shown)
            hits.append(f"  стр.{i}: {shown}")
    print(Path(path).parent.name + "\\" + Path(path).name + f": {len(hits)} подозрительных строк")
    for h in hits:
        print(h)
