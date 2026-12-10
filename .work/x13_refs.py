# -*- coding: utf-8 -*-
"""X13: адреса CONTRACT-PIN и якоря DELIVERY-MAP — по замеру, не по памяти."""
import pathlib
import re

# Замер сейчас (rg по файлам):
#   canonical 119, _facade_path 139, note_break 520, state_payload 610,
#   mcp_server._note_pin_break 3377, pin_break_reason 2487,
#   gate.check_contract_pin 469, gate.check_pins_artifact 532.
PAIRS = [
    ("(`src/ragraf/pin.py:131`)", "(`src/ragraf/pin.py:139`)"),
    ("Каноническая форма (`src/ragraf/pin.py:158`)", "Каноническая форма (`src/ragraf/pin.py:119`)"),
    ("(`src/ragraf/pin.py:111`). Поэтому порядок ключей",
     "(`src/ragraf/pin.py:119`). Поэтому порядок ключей"),
    ("`src/ragraf/pin.py:599`)", "`src/ragraf/pin.py:610`)"),
    ("(`src/ragraf/pin.py:509`)", "(`src/ragraf/pin.py:520`)"),
    ("`tools/release/gate_release.py:487`)", "`tools/release/gate_release.py:532`)"),
]

doc = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = doc.read_text(encoding="utf-8")
for old, new in PAIRS:
    if old == new:
        continue
    count = text.count(old)
    print(f"CONTRACT-PIN {count} × {old[:48]}")
    if count == 0:
        raise SystemExit(f"якорь не найден: {old}")
    text = text.replace(old, new)
doc.write_text(text, encoding="utf-8", newline="\n")

# Якоря пар: чекер хранит ТОЧНЫЙ текст строки документа. После правки адресов
# строка изменилась, поэтому старый якорь в трёх копиях заменяется на текущую.
tool = pathlib.Path("tools/check_line_refs.py")
tool_text = tool.read_text(encoding="utf-8")


def current_line(marker: str) -> str:
    for line in doc.read_text(encoding="utf-8").splitlines():
        if marker in line:
            return line
    raise SystemExit(f"строка с признаком не найдена: {marker}")


ANCHORS = [
    ("| MCP, неизвестный инструмент |", "docs/03_implementation/CONTRACT-PIN.md"),
    ("| MCP, ошибка аргументов |", "docs/03_implementation/CONTRACT-PIN.md"),
]

for marker, _doc in ANCHORS:
    new_line = current_line(marker)
    pattern = re.compile(r"anchor='" + re.escape("| " + marker.strip("| ")) + r"[^']*'")
    matches = pattern.findall(tool_text)
    print(marker, "якорей:", len(matches))
    if not matches:
        raise SystemExit(f"якорь не найден в инструменте: {marker}")
    for old in set(matches):
        if old == f"anchor='{new_line}'":
            continue
        tool_text = tool_text.replace(old, f"anchor='{new_line}'")
tool.write_text(tool_text, encoding="utf-8", newline="\n")
print("якоря обновлены")
