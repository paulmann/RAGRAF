#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Собрать дерево из HEAD репозитория сайта — песочница для красной пробы гейта.

Побайтово: `git show` читается как байты, поэтому переводы строк не меняются
(измеренная ловушка PowerShell: конвейер `git show | Out-File` даёт CRLF).

Запуск: python build_head_tree.py <каталог-приёмник>
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")
PATHS = (
    "src/Sections/Editions.php",
    "src/Sections/LicensePage.php",
    "public/index.php",
    "public/sitemap.xml",
    "languages/site-ru_RU.php",
    "languages/site-en_US.php",
    "languages/site-de_DE.php",
    "languages/site-zh_CN.php",
)


def main() -> int:
    if len(sys.argv) < 2:
        print("укажите каталог-приёмник")
        return 2
    target = Path(sys.argv[1])
    for rel in PATHS:
        raw = subprocess.run(
            ["git", "-C", str(REPO), "show", f"HEAD:{rel}"],
            capture_output=True,
            check=True,
        ).stdout
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        print(f"{rel}: {len(raw)} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
