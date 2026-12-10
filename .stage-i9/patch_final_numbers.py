"""Финальные числа: активная ревизия rev-0892 (927 файлов / 5 796 / 77 983) и хэши таблицы.

Порядок важен: сначала числа в шести документах и в PLAN, затем пересчёт хэшей
таблицы источников (файлы к этому моменту уже окончательные), иначе таблица
описывала бы предыдущую редакцию.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

NUMBERS = {
    "README.md": [
        ("951 files, 5 796 nodes and 77 983 edges", "927 files, 5 796 nodes and 77 983 edges"),
    ],
    "community/README.ru.md": [
        ("файлов — 951, узлов — 5 796, рёбер — 77 983", "файлов — 927, узлов — 5 796, рёбер — 77 983"),
    ],
    "community/README.de.md": [
        ("951 Dateien, 5 796 Knoten und 77 983 Kanten", "927 Dateien, 5 796 Knoten und 77 983 Kanten"),
    ],
    "community/README.es.md": [
        ("951 archivos, 5 796 nodos y 77 983 aristas", "927 archivos, 5 796 nodos y 77 983 aristas"),
    ],
    "community/README.hi.md": [
        ("951 फ़ाइलें, 5 796 नोड और 77 983 किनारे", "927 फ़ाइलें, 5 796 नोड और 77 983 किनारे"),
    ],
    "community/README.zh.md": [
        ("951 个文件、5 796 个节点、77 983 条边", "927 个文件、5 796 个节点、77 983 条边"),
    ],
    "docs/00_plan/PLAN.md": [
        ("| активная ревизия | **rev-0880**: 951 файл / 5 796 узлов / 77 983 ребра, `capability=full`",
         "| активная ревизия | **rev-0892**: 927 файлов / 5 796 узлов / 77 983 ребра, `capability=full`"),
        ("| сверка ревизии с корпусом | 951 в записи = 951 в скане = 951 путь",
         "| сверка ревизии с корпусом | 927 в записи = 927 в скане = 927 путей"),
    ],
}

SOURCES = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
ROW = re.compile(r"^\| (community/[^ |]+) \| ([^|]+) \| ([0-9a-f]{64}) \| ([0-9a-f]{64}) \| ([^|]+) \| ([^|]+) \|$")


def main() -> int:
    problems: list[str] = []
    for rel, edits in NUMBERS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for old, new in edits:
            if text.count(old) != 1:
                problems.append(f"{rel}: {old[:40]!r} — вхождений {text.count(old)}")
                continue
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"числа обновлены: {rel}")

    lines = SOURCES.read_text(encoding="utf-8").splitlines()
    updated = 0
    for index, line in enumerate(lines):
        match = ROW.match(line)
        if not match:
            continue
        rel, source, main_hash, tree_hash, same, target = [g.strip() for g in match.groups()]
        path = ROOT / rel
        if not path.is_file():
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual == tree_hash:
            continue
        if same.lower() == "да" and main_hash != actual:
            problems.append(f"{rel}: помечен «да», но хэши разные — признак надо менять")
        lines[index] = f"| {rel} | {source} | {main_hash} | {actual} | {same} | {target} |"
        updated += 1
        print(f"хэш пересчитан: {rel} ({tree_hash[:12]}… → {actual[:12]}…)")
    SOURCES.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"строк таблицы обновлено: {updated}")
    for problem in problems:
        print(f"СТОП: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
