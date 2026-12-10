# -*- coding: utf-8 -*-
"""Перенос адреса build_release.py после добавления package_src."""
import pathlib

pairs = [
    ("docs/03_implementation/CONTRACT-PIN.md",
     "(`tools/release/build_release.py:173`)",
     "(`tools/release/build_release.py:191`)"),
    ("CHANGELOG.md",
     "(`tools/release/build_release.py:173`)",
     "(`tools/release/build_release.py:191`)"),
    ("tools/check_line_refs.py",
     "`tools/release/build_release.py:173`",
     "`tools/release/build_release.py:191`"),
]
for rel, old, new in pairs:
    path = pathlib.Path(rel)
    text = path.read_text(encoding="utf-8")
    print(rel, text.count(old))
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
