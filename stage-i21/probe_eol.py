# -*- coding: utf-8 -*-
"""Переводы строк и BOM файлов, которые предстоит править."""
from __future__ import annotations

import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
for name in ["tools/Invoke-ProjectDoctrine.ps1", "tools/release/manifest.toml",
             "AGENTS.md", "docs/AGENTS-context.md",
             "docs/03_implementation/RELEASE-SOURCES.md", "tools/check_bom_crlf.py"]:
    data = (root / name).read_bytes()
    print(f"{name}: байт {len(data)}, CRLF {data.count(bytes([13, 10]))}, "
          f"LF {data.count(bytes([10]))}, BOM {data[:3] == bytes([0xEF, 0xBB, 0xBF])}")
