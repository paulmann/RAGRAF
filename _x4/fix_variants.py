"""Объявление вариантов навыка: источник изменился после X4 (точечная правка).

Числа поверхности в источнике `SKILL.md` стали 78/71 (было 77/70). Копии harness
и claude-plugin написаны под свой вход и чисел поверхности не называют, поэтому
меняются только `sha256_source` и запись в `note`: пара остаётся объявленной, а
не «забытой синхронизацией».
"""

import hashlib
import json
import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
source = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"
sha = hashlib.sha256(source.read_bytes()).hexdigest()

path = ROOT / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
text = path.read_text(encoding="utf-8")
old_hash = "08549cfd1efd8e959de6ea5702b195eae6fba77512c0c13f98b3b43ab0942a4a"
assert text.count(old_hash) == 2, text.count(old_hash)
text = text.replace(old_hash, sha)

note_tail = "пересобраны только пары объявления."
addition = ("пересобраны только пары объявления. 09.11.2026 (X4): числа источника "
            "обновлены — 78 инструментов и 71 операция (добавлена `quality_pair`); "
            "текст копии чисел поверхности не называет, поэтому пересобран только "
            "хеш источника.")
assert text.count(note_tail) == 2, text.count(note_tail)
text = text.replace(note_tail, addition)

data = json.loads(text)
for variant in data["variants"]:
    block = (variant.get("files") or {}).get("SKILL.md") or {}
    if block.get("mode") == "declared":
        assert block["declared"]["sha256_source"] == sha, variant["name"]
path.write_text(text, encoding="utf-8", newline="\n")
print(f"VARIANTS.json: sha256_source -> {sha[:12]}, заметки дополнены")
