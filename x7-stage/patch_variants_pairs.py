"""Пересборка объявленных пар навыка после правки источника (X7)."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
VARIANTS = ROOT / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
SOURCE = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"

source_hash = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
data = json.loads(VARIANTS.read_text(encoding="utf-8"))
print(f"источник SKILL.md: {source_hash[:12]}")

changed = 0
for variant in data.get("variants") or []:
    files = variant.get("files") or {}
    entry = files.get("SKILL.md") or {}
    if str(entry.get("mode")) != "declared":
        continue
    declared = entry.setdefault("declared", {})
    roots = [str(copy.get("root")) for copy in variant.get("copies") or []
             if copy.get("root")]
    copy_hash = ""
    for root in roots:
        path = pathlib.Path(root.replace("~", str(pathlib.Path.home())))
        if not path.is_absolute():
            path = ROOT / path
        candidate = path / "SKILL.md"
        if candidate.exists():
            copy_hash = hashlib.sha256(candidate.read_bytes()).hexdigest()
            break
    declared["sha256_source"] = source_hash
    if copy_hash:
        declared["sha256_copy"] = copy_hash
    note = str(declared.get("note") or "")
    addition = (" 09.11.2026 (X7): числа источника обновлены — 83 инструмента и "
                "76 операций (добавлены `stale_cascade` и `quality_trace`); текст "
                "копии чисел поверхности не называет, поэтому пересобрана пара "
                "объявления.")
    if "X7" not in note:
        declared["note"] = (note + addition).replace("  ", " ").strip()
    changed += 1
    print(f"[ok ] вариант {variant.get('name')}: пара пересобрана "
          f"(источник {source_hash[:12]}, копия {copy_hash[:12]})")

if not changed:
    print("[FAIL] ни одной объявленной пары не найдено")
    sys.exit(1)

VARIANTS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")
print("[done]")
