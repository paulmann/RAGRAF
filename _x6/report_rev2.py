"""Отчёт X6: номер ревизии после пересборки, вызванной чтением."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\plans\X6-REPORT-2026-11-09.md")
text = p.read_text(encoding="utf-8")
pairs = (
    ("**`rev-1489`: 974 файла, 7 027 узлов, 98 118 рёбер**",
     "**`rev-1489`, затем `rev-1490` (пересборка после чтения через CLI): "
     "974 файла, 7 027 узлов, 98 118 рёбер**"),
    ("| **`rev-1489` (974 файла, 7 027 узлов, 98 118 рёбер)** |",
     "| **`rev-1490` (974 файла, 7 027 узлов, 98 118 рёбер)** |"),
    ("| `tools/check_corpus_revision.py` | rev-1489: 974 файла в записи и в скане |",
     "| `tools/check_corpus_revision.py` | rev-1490: 974 файла в записи и в скане |"),
)
for old, new in pairs:
    if text.count(old) != 1:
        print(f"!! образцов {text.count(old)}: {old[:50]}")
        continue
    text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("отчёт X6: номер ревизии обновлён")
