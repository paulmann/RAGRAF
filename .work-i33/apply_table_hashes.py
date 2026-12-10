"""И33: пересчитать живые хеши в таблице источников по факту."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
TABLE = REPO / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
STAMP = "bak-20261030-stage7-hash"
HEX = re.compile(r"\b[0-9a-f]{64}\b")

lines = TABLE.read_text(encoding="utf-8").splitlines(keepends=True)
changed = 0
for index, line in enumerate(lines):
    if not line.startswith("| ") or line.startswith("|---") or line.startswith("| путь"):
        continue
    cells = line.split("|")
    if len(cells) < 6:
        continue
    rel = cells[1].strip()
    if not rel or rel.startswith("-"):
        continue
    target = REPO / rel
    if not target.is_file():
        continue
    actual = hashlib.sha256(target.read_bytes()).hexdigest()
    hashes = [m.group(0) for m in HEX.finditer(line)]
    if not hashes or hashes[-1] == actual:
        continue
    lines[index] = line.replace(hashes[-1], actual)
    changed += 1
    print(f"хеш обновлён: {rel}")

if changed:
    shutil.copy2(TABLE, TABLE.with_name(TABLE.name + "." + STAMP))
    TABLE.write_text("".join(lines), encoding="utf-8", newline="\n")
print(f"строк обновлено: {changed}")
