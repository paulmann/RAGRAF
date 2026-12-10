#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Таблица источников RELEASE-SOURCES.md на этапе И32 — в два шага.

Шаг `--before-publish`: у пяти переводов обновляется хэш В ДЕРЕВЕ (файлы
изменены: числа индекса), хэш публичного `main` остаётся прежним, признак
становится «нет». Это честное состояние ДО публикации: хэши разные, и таблица
это называет. Гейт поставки после этого проходит, потому что проверяет согласие
трёх вещей — файла, строки и признака, — а не наличие публикации.

Шаг `--after-publish <голова>`: голова сверки в шапке и во ВСЕХ адресах строк —
на новую; у пяти переводов хэш `main` равен хэшу дерева, признак — «да»; в
абзаце этапа вместо `rev-????` ставится запись, с которой сняты числа
(`rev-0424`).

Запуск:
    python patch_sources_i32.py <живое дерево> --before-publish
    python patch_sources_i32.py <живое дерево> --after-publish <40 знаков>
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
HEADER_OLD = "76cae58d3f91f2af6a3d81d0458dae0a7ba16bf1"
REVISION = "rev-0424"
TRANSLATIONS = [
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
]
OLD_HASHES = {
    "community/README.ru.md": "c347d4909308e5de03130c11235da7068197cbaa65f475828a239f240798b18b",
    "community/README.de.md": "06f1eed555e8f395a3bfdd9a469d2d501b895e7e41356c988ccb82e65214a6ce",
    "community/README.es.md": "39afcff6201be69e863dffe797e297f5763e86792e1b621ea387357bfc0ab5da",
    "community/README.hi.md": "7538517b0547ee0b1761bb1a1621d388c6785894e7950cabbcabe2f1436b36db",
    "community/README.zh.md": "8b2d6fa63b9b6852157843a1e2d86751c114bde5599cb72d676837591f84d500",
}
ROW = re.compile(r"^\| (?P<path>community/README\.[a-z]{2}\.md) \| (?P<source>[^|]+)\| (?P<main>[0-9a-f]{64}) \| "
                 r"(?P<tree>[0-9a-f]{64}) \| (?P<same>[^|]+)\| (?P<shipped>[^|]+)\|$")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rewrite_rows(text: str, mode: str, head: str) -> tuple[str, dict[str, str]]:
    """Переписать строки переводов в таблице; вернуть текст и отчёт по файлам."""
    report: dict[str, str] = {}
    out: list[str] = []
    for line in text.split("\n"):
        match = ROW.match(line)
        if not match or match.group("path") not in TRANSLATIONS:
            out.append(line)
            continue
        relative = match.group("path")
        actual = digest(ROOT / relative)
        source = match.group("source")
        if mode == "after":
            source = source.replace(HEADER_OLD, head)
            main = actual
            same = " да "
            report[relative] = f"{OLD_HASHES[relative][:12]}… → main=дерево={actual[:12]}…, «да»"
        else:
            main = match.group("main")
            same = " нет "
            report[relative] = f"дерево={match.group('tree')[:12]}… → {actual[:12]}…, «нет»"
        out.append(f"| {relative} | {source}| {main} | {actual} | {same}| {match.group('shipped')}|")
    return "\n".join(out), report


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[2] not in ("--before-publish", "--after-publish"):
        print(__doc__)
        return 2
    mode = "after" if sys.argv[2] == "--after-publish" else "before"
    head = ""
    if mode == "after":
        head = sys.argv[3] if len(sys.argv) > 3 else ""
        if len(head) != 40 or any(char not in "0123456789abcdef" for char in head.lower()):
            print("нужен полный sha1-коммит головы (40 знаков)")
            return 2

    text = DOC.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    text, report = rewrite_rows(text, mode, head)
    if len(report) != len(TRANSLATIONS):
        print(f"переписано строк: {len(report)} из {len(TRANSLATIONS)} — таблица не та")
        return 1
    for relative, note in sorted(report.items()):
        print(f"{relative}: {note}")

    if mode == "after":
        heads = text.count(HEADER_OLD)
        text = text.replace(HEADER_OLD, head)
        print(f"адресов с головой обновлено: {heads}")
        if text.count("rev-????") != 1:
            print("в абзаце этапа не один `rev-????` — подставлять нечего")
            return 1
        text = text.replace("rev-????", REVISION, 1)
        print(f"запись чисел в абзаце: {REVISION}")

    DOC.write_text(text, encoding="utf-8", newline="\n")
    data = DOC.read_bytes()
    print(f"записано: {len(data)} байт, BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
