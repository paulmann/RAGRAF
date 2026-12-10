"""Доводка: строки таблицы и список чистки (порядок записи был неверным).

Причина отказа: запись таблицы стояла ПОСЛЕ проверки списка чистки, а якорь
списка оказался другим (в нём нет `community/README.ru.md` — файл едет как
`README.md`). Поэтому таблица не записалась вовсе. Здесь записи независимы.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
NAMES = ["README.de.md", "README.es.md", "README.hi.md", "README.zh.md"]
COMMIT = "59ec2618a6225fa83bebed20fc6c0d190f62512d"
SOURCES = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
BOM = ROOT / "tools/check_bom_crlf.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    text = SOURCES.read_text(encoding="utf-8")
    anchor = "| community/README.ru.md |"
    for name in NAMES:
        row = (f"| community/{name} | https://github.com/paulmann/RAGRAF/blob/{COMMIT}/{name} "
               f"| {sha(ROOT / 'community' / name)} | {sha(ROOT / 'community' / name)} "
               f"| да | {name} |")
        if f"| community/{name} |" in text:
            print(f"  таблица: строка для {name} уже есть")
            continue
        if text.count(anchor) != 1:
            print(f"ОТКАЗ таблица: якорь встречается {text.count(anchor)} раз")
            return 1
        text = text.replace(anchor, row + "\n" + anchor)
        print(f"  таблица источников: строка для {name}")
    SOURCES.write_bytes(text.encode("utf-8"))

    bom = BOM.read_text(encoding="utf-8")
    marker = '    "README.md",'
    if bom.count(marker) != 1:
        print(f"ОТКАЗ список чистки: якорь встречается {bom.count(marker)} раз")
        return 1
    missing = [name for name in NAMES if f'"community/{name}"' not in bom]
    if missing:
        additions = "".join(f'    "community/{name}",\n' for name in missing)
        bom = bom.replace(marker, marker + "\n" + additions.rstrip("\n"))
        BOM.write_bytes(bom.encode("utf-8"))
        print(f"  check_bom_crlf: добавлены {missing}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
