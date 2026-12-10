# -*- coding: utf-8 -*-
"""X13: операция contract_pin_history в перечне возможности contract-pin."""
import json
import pathlib

path = pathlib.Path("src/ragraf/edition_baseline.json")
raw = path.read_text(encoding="utf-8")
data = json.loads(raw)
changed = 0
for feature in data.get("features", []):
    if feature.get("name") != "contract-pin":
        continue
    operations = feature.get("operations") or []
    if "contract_pin_history" in operations:
        print("уже есть")
        break
    feature["operations"] = sorted(operations + ["contract_pin_history"])
    changed += 1
if changed != 1:
    raise SystemExit("возможность contract-pin не найдена или уже правилась")
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                newline="\n")
print("операции возможности:", json.dumps(
    [f["operations"] for f in data["features"] if f["name"] == "contract-pin"][0],
    ensure_ascii=False))
