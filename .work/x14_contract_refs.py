# -*- coding: utf-8 -*-
"""X14 (шаг 4): адреса CONTRACT-PIN — по замеру, каждый отдельно.

Якоря пар этого документа — заголовки, а адрес стоит в тексте ниже, поэтому
универсальный перенос их не берёт. Здесь правится ровно то, что перечислено.
"""
import pathlib
import re

DOC = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
PAIRS = [
    ("pin.py:139", "src/ragraf/pin.py", "def _facade_path"),
    ("pin.py:191", "src/ragraf/pin.py", "def description"),
    ("pin.py:119", "src/ragraf/pin.py", "def canonical"),
    ("pin.py:610", "src/ragraf/pin.py", "def state_payload"),
    ("pin.py:520", "src/ragraf/pin.py", "def note_break"),
    ("cli.py:571", "src/ragraf/cli.py", "def _note_pin_break"),
    ("mcp_server.py:3409", "src/ragraf/mcp_server.py", "def _note_pin_break"),
    ("mcp_server.py:2519", "src/ragraf/mcp_server.py", "def pin_break_reason"),
    ("gate_release.py:507", "tools/release/gate_release.py", "def check_contract_pin"),
    ("gate_release.py:532", "tools/release/gate_release.py", "def check_pins_artifact"),
]


def measured(path: str, marker: str) -> int | None:
    body = pathlib.Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    hits = [index + 1 for index, line in enumerate(body) if marker in line]
    return hits[0] if hits else None


text = DOC.read_text(encoding="utf-8")
for old, path, marker in PAIRS:
    line = measured(path, marker)
    if line is None:
        print("признак не найден:", path, marker)
        continue
    new = f"{old.split(':')[0]}:{line}"
    if old == new:
        continue
    count = text.count(old)
    print(f"{old} → {new} ({count} совпадений, {marker})")
    if count != 1:
        raise SystemExit(f"адрес {old} встречается {count} раз — правка остановлена")
    text = text.replace(old, new)
DOC.write_text(text, encoding="utf-8", newline="\n")
print("готово")
