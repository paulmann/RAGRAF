"""Пересчитать столбец «sha256 в дереве» в таблице источников поставки.

Признак «совпадает с публичным main» НЕ меняется: он уже «нет» у этих строк,
потому что правки этапа 9 локальны, публикация (этап 6) отложена решением
владельца. Меняется только хэш дерева — по факту байтов.
"""

from __future__ import annotations

import hashlib
import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"

FILES = ["community/CHANGELOG.md", "community/CITATION.cff", "community/README.ru.md",
         "community/README.de.md", "community/README.es.md", "community/README.hi.md",
         "community/README.zh.md"]

ROW = re.compile(r"^\| (community/[^ |]+) \| ([^|]+) \| ([0-9a-f]{64}) \| ([0-9a-f]{64}) \| ([^|]+) \| ([^|]+) \|$")


def main() -> int:
    lines = DOC.read_text(encoding="utf-8").splitlines()
    updated = 0
    same_flag_mismatch: list[str] = []
    for index, line in enumerate(lines):
        match = ROW.match(line)
        if not match:
            continue
        rel, source, main_hash, tree_hash, same, target = [g.strip() for g in match.groups()]
        if rel not in FILES:
            continue
        actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
        if actual == tree_hash:
            continue
        lines[index] = f"| {rel} | {source} | {main_hash} | {actual} | {same} | {target} |"
        updated += 1
        print(f"{rel}: дерево {tree_hash[:12]}… → {actual[:12]}… (совпадает: {same})")
        if same.lower() == "да" and main_hash != actual:
            same_flag_mismatch.append(rel)
    DOC.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"строк обновлено: {updated}")
    for rel in same_flag_mismatch:
        print(f"ВНИМАНИЕ: {rel} помечен «да», но хэши разные — признак надо менять")
    return 0 if not same_flag_mismatch else 1


if __name__ == "__main__":
    sys.exit(main())
