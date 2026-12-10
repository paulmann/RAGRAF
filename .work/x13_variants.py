# -*- coding: utf-8 -*-
"""X13: пересобрать пары объявления (источник ↔ копия) после правки чисел навыка."""
import hashlib
import json
import pathlib

VARIANTS = pathlib.Path("docs/skills/ragraf-core/VARIANTS.json")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


data = json.loads(VARIANTS.read_text(encoding="utf-8"))
source_root = pathlib.Path(data["source"])
NOTE = (" 10.11.2026 (X13): в источнике обновлены действующие числа (85 инструментов, "
        "78 операций — добавлена операция `contract_pin_history`, журнал смен набора); "
        "текст копии чисел поверхности не называет, поэтому пересобрана только пара "
        "объявления источника.")
updated = 0
for variant in data["variants"]:
    files = variant.get("files") or {}
    entry = files.get("SKILL.md")
    if not entry or entry.get("mode") != "declared":
        continue
    declared = entry["declared"]
    source_hash = sha(source_root / "SKILL.md")
    if declared["sha256_source"] == source_hash:
        print(variant["name"], "без изменений")
        continue
    declared["sha256_source"] = source_hash
    if NOTE.strip() not in str(declared.get("note", "")):
        declared["note"] = str(declared.get("note", "")).rstrip() + NOTE
    updated += 1
    print(variant["name"], "источник", source_hash[:12])

if not updated:
    raise SystemExit("ни одна пара не требует пересборки")
VARIANTS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                    newline="\n")
print("объявление обновлено, пар:", updated)
