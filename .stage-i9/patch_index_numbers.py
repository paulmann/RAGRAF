"""Обновить числа собственного индекса в шести документах и в PLAN.

Числа берутся из активной записи ревизии (`rev`), а не из головы: после правок
этапа 9 индекс стал rev-0880 — 951 файл / 5 796 узлов / 77 983 ребра.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = {
    "README.md": [
        ("945 files, 5 740 nodes and 77 240 edges",
         "951 files, 5 796 nodes and 77 983 edges", 1),
    ],
    "community/README.ru.md": [
        ("файлов — 945, узлов — 5 740, рёбер — 77 240",
         "файлов — 951, узлов — 5 796, рёбер — 77 983", 1),
    ],
    "community/README.de.md": [
        ("945 Dateien, 5 740 Knoten und 77 240 Kanten",
         "951 Dateien, 5 796 Knoten und 77 983 Kanten", 1),
    ],
    "community/README.es.md": [
        ("945 archivos, 5 740 nodos y 77 240 aristas",
         "951 archivos, 5 796 nodos y 77 983 aristas", 1),
    ],
    "community/README.hi.md": [
        ("945 फ़ाइलें, 5 740 नोड और 77 240 किनारे",
         "951 फ़ाइलें, 5 796 नोड और 77 983 किनारे", 1),
    ],
    "community/README.zh.md": [
        ("945 个文件、5 740 个节点、77 240 条边",
         "951 个文件、5 796 个节点、77 983 条边", 1),
    ],
    "docs/00_plan/PLAN.md": [
        ("| активная ревизия | **rev-0867**: 945 файлов / 5 740 узлов / 77 240 рёбер, `capability=full`",
         "| активная ревизия | **rev-0880**: 951 файл / 5 796 узлов / 77 983 ребра, `capability=full`", 1),
        ("| сверка ревизии с корпусом | 945 в записи = 945 в скане = 945 путей",
         "| сверка ревизии с корпусом | 951 в записи = 951 в скане = 951 путь", 1),
    ],
}


def main() -> int:
    problems: list[str] = []
    for rel, edits in EDITS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for old, new, expected in edits:
            count = text.count(old)
            if count != expected:
                problems.append(f"{rel}: {old[:40]!r} — вхождений {count}, ожидалось {expected}")
                continue
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"обновлён {rel}")
    for problem in problems:
        print(f"СТОП: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
