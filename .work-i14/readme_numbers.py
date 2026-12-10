"""Снимок README приведён к активной ревизии (числа — из записи ревизии)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
README = ROOT / "README.md"


def human(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def main() -> int:
    raw = subprocess.run([sys.executable, str(ROOT / "tools/rev_snapshot.py")],
                         capture_output=True, text=True, encoding="utf-8")
    row = json.loads(raw.stdout)
    print(f"активная ревизия: {row}")

    text = README.read_text(encoding="utf-8")
    pattern = re.compile(r"индекс RAGRAF — [\d  ]+ файл\w*, [\d  ]+ узл\w* и [\d  ]+ р[её]б\w*")
    match = pattern.search(text)
    if not match:
        print("ОТКАЗ: снимок в README не найден")
        return 1
    print(f"было: {match.group(0)}")
    edition = (f"индекс RAGRAF — {human(row['files'])} файла, {human(row['nodes'])} узла и "
               f"{human(row['edges'])} рёбер")
    if match.group(0) == edition:
        print("снимок уже соответствует активной ревизии")
        return 0
    README.write_bytes((text[:match.start()] + edition + text[match.end():]).encode("utf-8"))
    print(f"стало: {edition}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
