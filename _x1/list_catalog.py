from __future__ import annotations

import json
import pathlib

data = json.loads(pathlib.Path(r"C:\AutoClaw\RAGRAF\catalog\catalog.json").read_text(encoding="utf-8"))
print(type(data), list(data)[:5])
entries = data.get("entries") if isinstance(data, dict) else data
print(type(entries), len(entries))
items = entries.items() if isinstance(entries, dict) else [(None, item) for item in entries]
for key, item in items:
    root = str((item or {}).get("root") or "") if isinstance(item, dict) else str(item)
    if "temp" in root.lower() or "ragraf-prov" in root.lower() or "ragraf-doclayer" in root.lower():
        print("LEAK", key, root)
