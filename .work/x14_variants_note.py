# -*- coding: utf-8 -*-
"""X14: пометка в объявлении говорит правду о том, ЧТО изменилось."""
import json
import pathlib

path = pathlib.Path("docs/skills/ragraf-core/VARIANTS.json")
data = json.loads(path.read_text(encoding="utf-8"))
NOTE = (" 10.11.2026 (X14): числа источника обновлены (86 инструментов, 79 операций — "
        "добавлена `contract_pin_sample`, проба поведения); текст копии чисел "
        "поверхности не называет, поэтому пересобрана только пара объявления источника.")
updated = 0
for variant in data["variants"]:
    entry = (variant.get("files") or {}).get("SKILL.md")
    if not entry or entry.get("mode") != "declared":
        continue
    note = str(entry["declared"].get("note", ""))
    if NOTE.strip() in note:
        continue
    # Прошлая пометка X13 утверждала те же числа — она описывала ДРУГОЙ набор
    # (78/85), теперь это история, и оставлять её как единственную нельзя.
    entry["declared"]["note"] = note.rstrip() + NOTE
    updated += 1
if not updated:
    raise SystemExit("пометки не требуют правки")
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
                newline="\n")
print("пометок обновлено:", updated)
