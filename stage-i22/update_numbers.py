# -*- coding: utf-8 -*-
"""Числа индекса во всех шести документах — по одной активной записи ревизии.

Зачем отдельный инструмент. Числа живут в шести файлах на шести языках, и
обновлять их руками — это ровно тот способ, которым они расходятся: обновили
пять, забыли шестой. Источник один (запись ревизии), а формы записи объявлены
таблицей.

Измеренный дефект первой редакции (27.10.2026): вид формы выводился из числа
групп образца («семь групп — есть префикс, шесть — нет»). У русской формы групп
шесть, но префикс (текст перед числом) есть, поэтому числа вставились дважды:
«собственный 8608605 1585 15867 72167 721». Вид объявлен явно (`bare` или
`prefix`), а не угадан; восстановление строки проверяется повторным прогоном
(«уже совпадает» на неизменном дереве).

Запуск: python update_numbers.py <живое дерево> <конфиг корпуса> [--dry]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

#: (файл, образец, язык, вид). `prefix` — образец начинается с текста перед
#: числом; `bare` — с самого числа.
FORMS = [
    (
        "README.md",
        r"(the RAGRAF index itself — )([\d ]+?)( files, )([\d ]+?)( nodes and )([\d ]+?)( edges)",
        "en",
        "prefix",
    ),
    (
        "community/README.ru.md",
        r"(индекс RAGRAF: файлов — )([\d ]+?)(, узлов — )([\d ]+?)(, рёбер — )(\d[\d ]*\d|\d)",
        "ru",
        "prefix",
    ),
    (
        "community/README.de.md",
        r"(— )([\d ]+?)( Dateien, )([\d ]+?)( Knoten und )([\d ]+?)( Kanten)",
        "de",
        "prefix",
    ),
    (
        "community/README.es.md",
        r"([\d ]+?)( archivos, )([\d ]+?)( nodos, )([\d ]+?)( aristas)",
        "es",
        "bare",
    ),
    (
        "community/README.hi.md",
        r"([\d ]+?)( फ़ाइलें, )([\d ]+?)( नोड, )([\d ]+?)( किनारे)",
        "hi",
        "bare",
    ),
    (
        "community/README.zh.md",
        r"([\d ]+?)( 个文件、)([\d ]+?)( 个节点、)([\d ]+?)( 条边)",
        "zh",
        "bare",
    ),
]


def snapshot(root: Path, project: Path) -> dict:
    tool = root / "tools" / "rev_snapshot.py"
    completed = subprocess.run(
        [sys.executable, str(tool), "--project", str(project)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    payload = None
    for line in reversed((completed.stdout or "").splitlines()):
        if line.strip().startswith("{"):
            payload = json.loads(line)
            break
    if not payload or "files" not in payload:
        raise SystemExit(f"ОТКАЗ: запись ревизии не прочитана: {completed.stderr[-300:]}")
    return payload


def pretty(value: int) -> str:
    """Число с пробелом как разделителем разрядов — одинаково во всех шести формах."""
    return f"{value:,}".replace(",", " ")


def rebuild(groups: tuple[str, ...], kind: str, files: int, nodes: int, edges: int) -> str:
    """Собрать строку чисел и литералов по объявленному виду формы."""
    if kind == "prefix":
        # Литералы стоят на чётных индексах, начиная с 2; у формы из семи групп
        # последний литерал (« edges», « Kanten») идёт после третьего числа.
        tail = groups[6] if len(groups) > 6 else ""
        return (groups[0] + pretty(files) + groups[2] + pretty(nodes) + groups[4]
                + pretty(edges) + tail)
    return (pretty(files) + groups[1] + pretty(nodes) + groups[3] + pretty(edges)
            + groups[5])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("project")
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)
    project = Path(args.project)

    active = snapshot(root, project)
    files, nodes, edges = active["files"], active["nodes"], active["edges"]
    rev = active["rev_id"]
    print(f"активная запись: {rev} — {pretty(files)} / {pretty(nodes)} / {pretty(edges)}")

    problems = 0
    for relative, pattern, language, kind in FORMS:
        path = root / relative
        text = path.read_text(encoding="utf-8")
        matches = list(re.finditer(pattern, text))
        if len(matches) != 1:
            print(f"ОТКАЗ: {relative} ({language}) — образец совпал {len(matches)} раз")
            problems += 1
            continue
        match = matches[0]
        old = match.group(0)
        updated = text[: match.start()] + rebuild(match.groups(), kind, files, nodes, edges) \
            + text[match.end():]
        changed = updated != text
        # Подпись ревизии — только в ТОЙ строке, где стоят числа: рядом живут
        # чужие подписи (`bench/results/M2_rev-0012.json`, `M2_rev-0025.json`),
        # и замена по всему файлу переписала бы имена артефактов.
        line_start = updated.rfind("\n", 0, match.start()) + 1
        line_end = updated.find("\n", match.end())
        line_end = len(updated) if line_end < 0 else line_end
        line = updated[line_start:line_end]
        labels = sorted(set(re.findall(r"rev-\d{4}", line)))
        if len(labels) == 1 and labels[0] != rev:
            updated = (updated[:line_start] + line.replace(labels[0], rev)
                       + updated[line_end:])
            changed = True
        elif len(labels) > 1:
            print(f"ОТКАЗ: {relative} — в строке чисел подписей {len(labels)}: "
                  f"{', '.join(labels)}")
            problems += 1
            continue
        print(f"{relative}: {'обновлён' if changed else 'уже совпадает'} "
              f"[{' | '.join(labels) or '—'} → {rev}]  {old[:60]!r}")
        if changed and not args.dry:
            path.write_bytes(updated.encode("utf-8"))
    if problems:
        print(f"ОТКАЗ: файлов с проблемой {problems} — правка неполная")
        return 1
    print("готово" if not args.dry else "сухой прогон: файлы не изменялись")
    return 0


if __name__ == "__main__":
    sys.exit(main())
