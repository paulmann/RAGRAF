# -*- coding: utf-8 -*-
"""Гигиена файлов этапа: BOM и CRLF."""
from __future__ import annotations

from pathlib import Path

for path in sorted(Path("stage-i21").glob("*")):
    if not path.is_file():
        continue
    data = path.read_bytes()
    print(f"{path.name}: {len(data)} б, CRLF {data.count(bytes([13, 10]))}, "
          f"BOM {data[:3] == bytes([0xEF, 0xBB, 0xBF])}")
