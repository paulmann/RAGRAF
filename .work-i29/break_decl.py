import json
from pathlib import Path
p = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i29\sandbox-wrap\docs\03_implementation\addresses.json")
d = json.loads(p.read_text(encoding="utf-8"))
d["baseline"]["external"] = 6          # объявление, не совпадающее с замером (8)
d["languages"].pop("zh")               # и язык, которого нет в объявлении
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print("объявление испорчено: external=6, язык zh убран")
