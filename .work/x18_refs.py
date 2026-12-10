# -*- coding: utf-8 -*-
"""X18: два адреса gate_release в CONTRACT-PIN — по замеру (руками, не переносом)."""
import pathlib

path = pathlib.Path("docs/03_implementation/CONTRACT-PIN.md")
text = path.read_text(encoding="utf-8")
pairs = [("tools/release/gate_release.py:593", "tools/release/gate_release.py:595"),
         ("tools/release/gate_release.py:656", "tools/release/gate_release.py:658")]
for old, new in pairs:
    count = text.count(old)
    print(f"{count} × {old}")
    if count != 1:
        raise SystemExit("адрес не найден один раз")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
