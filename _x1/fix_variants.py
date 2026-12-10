"""Обновление объявления пар навыка после правки источника (X1)."""

from __future__ import annotations

import hashlib
import json
import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
VAR = ROOT / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
SOURCE = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"

new_source = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
note_add = (" 09.11.2026: числа источника обновлены (77 инструментов, 70 операций — "
            "добавлены `doc_asof` и `dependents`, возможность `provenance`); тексты "
            "копий не менялись, пересобраны только пары объявления.")

raw = VAR.read_text(encoding="utf-8")
data = json.loads(raw)
changed = 0
for variant in data["variants"]:
    skill = (variant.get("files") or {}).get("SKILL.md") or {}
    declared = skill.get("declared") or {}
    if not declared:
        continue
    if declared.get("sha256_source") == new_source:
        entry = "уже обновлено"
    else:
        declared["sha256_source"] = new_source
        changed += 1
        entry = "обновлён"
    if "09.11.2026" not in declared.get("note", ""):
        declared["note"] = declared.get("note", "") + note_add
    print(f"{variant['name']}: {entry}")

VAR.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
               encoding="utf-8", newline="\n")
print("изменено пар:", changed, "новый sha256 источника:", new_source)
