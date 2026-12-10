"""Объявление вариантов навыка после X5: источник снова изменился.

Числа поверхности в источнике `SKILL.md` стали 79/72 (было 78/71). Копии harness и
claude-plugin чисел поверхности не называют, поэтому меняются только
`sha256_source` и запись в `note`.
"""

import hashlib
import json
import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
source = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"
sha = hashlib.sha256(source.read_bytes()).hexdigest()

path = ROOT / "docs" / "skills" / "ragraf-core" / "VARIANTS.json"
text = path.read_text(encoding="utf-8")
data = json.loads(text)

for variant in data["variants"]:
    block = (variant.get("files") or {}).get("SKILL.md") or {}
    if block.get("mode") != "declared":
        continue
    old = block["declared"]["sha256_source"]
    if old == sha:
        print(f"{variant['name']}: хеш уже верный")
        continue
    count = text.count(old)
    if count != 1:
        print(f"!! {variant['name']}: хеш встречается {count} раз")
        continue
    text = text.replace(old, sha, 1)
    print(f"{variant['name']}: {old[:12]} -> {sha[:12]}")

note_tail = "поэтому пересобран только хеш источника."
addition = ("поэтому пересобран только хеш источника. 09.11.2026 (X5): числа "
            "источника обновлены — 79 инструментов и 72 операции (добавлена "
            "`preflight`); текст копий чисел поверхности не называет.")
if "X5" not in text:
    count = text.count(note_tail)
    text = text.replace(note_tail, addition)
    print(f"заметки дополнены ({count} вхождений)")

path.write_text(text, encoding="utf-8", newline="\n")
check = json.loads(path.read_text(encoding="utf-8"))
for variant in check["variants"]:
    block = (variant.get("files") or {}).get("SKILL.md") or {}
    if block.get("mode") == "declared":
        assert block["declared"]["sha256_source"] == sha, variant["name"]
print("VARIANTS.json: объявление пересобрано")
