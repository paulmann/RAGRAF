"""Переименование ключа token → marker и обновление адреса реестра проверок.

Причина переименования измерена: сканер секретов поставки принял
`token="**/.ragraf/**"` за значение после имени учётного поля и забраковал
собственную сборку (`[secrets] tools/check_line_refs.py:83`). Ключ называется
`marker` — и точнее по смыслу (это признак в тексте, а не секрет).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TOOL = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i13\stage\tools\check_line_refs.py")


def main() -> int:
    text = TOOL.read_text(encoding="utf-8")
    before = text.count('token=')
    text = text.replace('token=', 'marker=')
    text = text.replace('pair["token"]', 'pair["marker"]')
    text = text.replace('pair[\'token\']', 'pair["marker"]')
    TOOL.write_bytes(text.encode("utf-8"))
    print(f"инструмент: заменено ключей token= → marker= : {before}; "
          f"осталось упоминаний 'token': {text.count('token')}")

    for name in ("AGENTS.md", "docs/AGENTS-context.md"):
        path = ROOT / name
        doc = path.read_text(encoding="utf-8")
        old = "(`tools/Invoke-ProjectDoctrine.ps1:2426`)"
        new = "(`tools/Invoke-ProjectDoctrine.ps1:2578`)"
        if doc.count(old) != 1:
            print(f"ОТКАЗ {name}: адрес реестра встречается {doc.count(old)} раз")
            return 1
        path.write_bytes(doc.replace(old, new).encode("utf-8"))
        print(f"  {name}: адрес реестра проверок 2426 → 2578")

    size = (ROOT / "AGENTS.md").stat().st_size
    print(f"AGENTS.md: {size} байт, запас бюджета {65536 - size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
