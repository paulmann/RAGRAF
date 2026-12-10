"""Вставка пар нового документа в check_line_refs.py и включение его в SCOPE.

Пары строятся замером (см. _x7/pairs.py): признак — строка целевого файла,
якорь — строка документа со ссылкой. Блок помечен как построенный замером,
чтобы следующая правка документа проверилась, а не «потерялась».
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
DOC = "docs/03_implementation/STAGES-X1-X6.md"
TOOL = ROOT / "tools" / "check_line_refs.py"

text = (ROOT / DOC).read_text(encoding="utf-8")
lines = text.split("\n")
REF = re.compile(r"`(src/[\w./-]+\.py|tools/[\w./-]+\.py|tests/[\w./-]+\.py):(\d+)`")

rows = []
for number, line in enumerate(lines, start=1):
    for match in REF.finditer(line):
        path, target = match.group(1), int(match.group(2))
        target_lines = (ROOT / path).read_text(encoding="utf-8").split("\n")
        body = target_lines[target - 1].strip()
        anchor = line.strip()[:90]
        marker = body if sum(1 for item in target_lines if item.strip() == body) == 1 else body[:60]
        rows.append((anchor, path, marker))

block_lines = [
    "# X1–X6 (09.11.2026): сводный документ этапов. Пары построены замером:",
    "# признак — строка целевого файла, якорь — строка документа со ссылкой.",
    "# Правка документа или кода рвёт пару, и это видно в прогоне.",
    "PAIRS = PAIRS + (",
]
for anchor, path, marker in rows:
    anchor = anchor.replace('"', '\\"')
    marker = marker.replace('"', '\\"')
    block_lines.append(f'    dict(doc="{DOC}",')
    block_lines.append(f'         anchor="{anchor}",')
    block_lines.append(f'         path="{path}", marker="{marker}"),')
block_lines.append(")")
block_lines.append("")
block = "\n".join(block_lines) + "\n"

source = TOOL.read_text(encoding="utf-8")
marker_line = "# Ловушка 54 (06.11.2026)"
assert source.count(marker_line) == 1
if DOC in source:
    print("пары уже вставлены")
else:
    source = source.replace(marker_line, block + marker_line, 1)
    old = '    "docs/03_implementation/CONTRACT-PIN.md",\n'
    new = old + f'    "{DOC}",\n'
    assert source.count(old) == 1
    source = source.replace(old, new, 1)
    TOOL.write_text(source, encoding="utf-8", newline="\n")
    print(f"вставлено пар: {len(rows)}; документ добавлен в SCOPE")
