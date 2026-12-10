# -*- coding: utf-8 -*-
"""X19: адреса gate_release в CONTRACT-PIN — по замеру (руками)."""
import pathlib
import re

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
gate = pathlib.Path("tools/release/gate_release.py")
body = gate.read_text(encoding="utf-8").splitlines()


def line_of(marker: str) -> int:
    hits = [index + 1 for index, line in enumerate(body) if marker in line]
    if not hits:
        raise SystemExit(f"признак не найден: {marker}")
    return hits[0]


text = path.read_text(encoding="utf-8")
pairs = []
for old_marker, new_marker in (("def check_contract_pin", "def check_contract_pin"),
                              ("def check_pins_artifact", "def check_pins_artifact")):
    pairs.append((line_of(old_marker), line_of(new_marker)))

# Найти текущие адреса в документе и заменить на измеренные по порядку.
found = re.findall(r"tools/release/gate_release\.py:(\d+)", text)
print("адреса в документе:", found)
measured = [line_of("def check_contract_pin"), line_of("def check_pins_artifact")]
print("измерено:", measured)
for old, new in zip(found, measured):
    if old == str(new):
        continue
    count = text.count(f"tools/release/gate_release.py:{old}")
    print(f"{old} → {new} ({count} раз)")
    if count != 1:
        raise SystemExit("адрес не уникален — правка остановлена")
    text = text.replace(f"tools/release/gate_release.py:{old}",
                        f"tools/release/gate_release.py:{new}")
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
