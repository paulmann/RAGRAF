# -*- coding: utf-8 -*-
"""X14: операция contract_pin_sample в перечне возможности contract-pin."""
import json
import pathlib

path = pathlib.Path("src/ragraf/edition_baseline.json")
data = json.loads(path.read_text(encoding="utf-8"))
changed = 0
for feature in data.get("features", []):
    if feature.get("name") != "contract-pin":
        continue
    operations = feature.get("operations") or []
    if "contract_pin_sample" in operations:
        print("уже есть")
        break
    feature["operations"] = sorted(operations + ["contract_pin_sample"])
    feature["title"] = (
        "пиннинг подписи операций: хеш описания (параметры с умолчаниями и ключи "
        "ответа) подтверждается человеком, расхождение и поломка клиента видны в "
        "журнале, история смен и проба поведения отвечают на «кто менял» и «что "
        "изменилось в результате»")
    changed += 1
if changed != 1:
    raise SystemExit("возможность contract-pin не найдена или уже правилась")
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                newline="\n")
print("операции:", [f["operations"] for f in data["features"]
                    if f["name"] == "contract-pin"][0])
