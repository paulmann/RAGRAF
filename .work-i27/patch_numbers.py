#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Числа собственного индекса: 863 файла / 5 178 узлов / 68 122 ребра (rev-0405).

Числа берутся из активной записи ревизии, а не из памяти: перед правкой их назвал
`tools/rev_snapshot.py`. Заодно обновляется подпись ревизии в абзаце — она
информационная, но оставлять в тексте старую значило бы называть прошлое состояние.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

OLD = ("861", "5 165", "67 914")
NEW = ("863", "5 178", "68 122")
OLD_REV = "`rev-0397`"
NEW_REV = "`rev-0405`"

EDITS: list[tuple[str, str, str]] = [
    (
        "README.md",
        f"{OLD[0]} files, {OLD[1]} nodes and {OLD[2]} edges",
        f"{NEW[0]} files, {NEW[1]} nodes and {NEW[2]} edges",
    ),
    (
        "community/README.ru.md",
        f"файлов — {OLD[0]}, узлов — {OLD[1]}, рёбер — {OLD[2]}",
        f"файлов — {NEW[0]}, узлов — {NEW[1]}, рёбер — {NEW[2]}",
    ),
    (
        "community/README.de.md",
        f"{OLD[0]} Dateien, {OLD[1]} Knoten und {OLD[2]} Kanten",
        f"{NEW[0]} Dateien, {NEW[1]} Knoten und {NEW[2]} Kanten",
    ),
    (
        "community/README.es.md",
        f"{OLD[0]} archivos, {OLD[1]} nodos y {OLD[2]} aristas",
        f"{NEW[0]} archivos, {NEW[1]} nodos y {NEW[2]} aristas",
    ),
    (
        "community/README.hi.md",
        f"{OLD[0]} फ़ाइलें, {OLD[1]} नोड और {OLD[2]} किनारे",
        f"{NEW[0]} फ़ाइलें, {NEW[1]} नोड और {NEW[2]} किनारे",
    ),
    (
        "community/README.zh.md",
        f"{OLD[0]} 个文件、{OLD[1]} 个节点、{OLD[2]} 条边",
        f"{NEW[0]} 个文件、{NEW[1]} 个节点、{NEW[2]} 条边",
    ),
]

REV_FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]


def main() -> int:
    problems: list[str] = []
    for relative, old, new in EDITS:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8")
        hits = text.count(old)
        if hits != 1:
            problems.append(f"{relative}: числа встречаются {hits} раз(а), а должны ровно один: {old!r}")
            continue
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        print(f"[ok] {relative}: {old} -> {new}")

    for relative in REV_FILES:
        path = ROOT / relative
        text = path.read_text(encoding="utf-8")
        hits = text.count(OLD_REV)
        if hits != 1:
            problems.append(f"{relative}: подпись ревизии встречается {hits} раз(а), а должна ровно один")
            continue
        path.write_text(text.replace(OLD_REV, NEW_REV), encoding="utf-8", newline="\n")
        print(f"[ok] {relative}: подпись ревизии {OLD_REV} -> {NEW_REV}")

    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        return 1
    print("числа обновлены в шести документах")
    return 0


if __name__ == "__main__":
    sys.exit(main())
