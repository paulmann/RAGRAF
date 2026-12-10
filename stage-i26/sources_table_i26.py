# -*- coding: utf-8 -*-
"""Таблица источников `RELEASE-SOURCES.md`: пересчёт строк по фактическим байтам.

Копия скрипта этапа И25 с сообщением этапа И26. Порядок между режимами
необратим (правило раздела 1 документа):

* `--mode pre`  — до публикации: в столбце «в дереве» новая фактическая сумма,
  столбец публикации и признак остаются прежними; изменённый файл честно
  помечается «нет» (так жили EULA между этапами И17 и И18, так живёт zh сейчас);
* `--mode post` — после публикации: заголовок называет новую голову, столбец
  публикации берётся из распакованного дерева `main`, признак — по равенству.

Проверяется не «написано ли да», а факт: при `post` каждая строка обязана дать
равенство, иначе скрипт печатает расхождение и НЕ пишет файл.

Запуск: python sources_table_i26.py --mode pre|post [--pub <каталог main>] [--head <sha>] [--dry]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import re
import sys
from pathlib import Path

REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\AutoClaw\RAGRAF"))
DOC = REPO / "docs/03_implementation/RELEASE-SOURCES.md"
COMMUNITY = REPO / "community"

ROW = re.compile(r"^\|\s*community/\S")
HEADER = re.compile(r"^\*\*Публичный `main` на момент сверки:\*\*")
HEADER_END = re.compile(r"origin/main[^)\n]*\)\.\s*$")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cells_of(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("pre", "post"), required=True)
    parser.add_argument("--pub")
    parser.add_argument("--head")
    parser.add_argument("--clone")
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()

    text = DOC.read_text(encoding="utf-8")
    if "\r\n" in text:
        print("ОТКАЗ: документ с CRLF — правка запрещена, сначала нормализовать")
        return 2
    lines = text.split("\n")

    existing: dict[str, list[str]] = {}
    order: list[str] = []
    for line in lines:
        if ROW.match(line):
            cells = cells_of(line)
            if len(cells) == 6:
                existing[cells[0]] = cells
                order.append(cells[0])

    files = sorted(
        p.relative_to(REPO).as_posix() for p in COMMUNITY.rglob("*") if p.is_file()
    )
    for name in files:
        if name not in existing:
            order.append(name)
            print(f"  новая строка для файла, которого не было в таблице: {name}")

    head = args.head
    if args.mode == "post":
        if not args.pub or not head:
            print("ОТКАЗ: режим post требует --pub и --head")
            return 2
        if not re.fullmatch(r"[0-9a-f]{40}", head):
            print("ОТКАЗ: голова должна быть полным sha1 (40 знаков)")
            return 2

    if len(order) != len(files):
        print(f"ОТКАЗ: строк {len(order)}, файлов {len(files)} — состав расходится")
        return 1

    new_rows: dict[str, str] = {}
    mismatches: list[str] = []
    for name in order:
        tree_hash = digest(REPO / name)
        old = existing.get(name)
        published = old[5] if old else Path(name).name
        if args.mode == "pre":
            main_hash = old[2] if old else tree_hash
            source = old[1] if old else ""
            same = "да" if main_hash == tree_hash else "нет"
        else:
            pub_path = Path(args.pub) / published
            if not pub_path.is_file():
                mismatches.append(f"{name}: нет {published} в распакованном main")
                continue
            main_hash = digest(pub_path)
            same = "да" if main_hash == tree_hash else "нет"
            if same != "да":
                mismatches.append(f"{name}: публикация {main_hash[:12]} ≠ дерево {tree_hash[:12]}")
            source = f"https://github.com/paulmann/RAGRAF/blob/{head}/{published}"
        new_rows[name] = f"| {name} | {source} | {main_hash} | {tree_hash} | {same} | {published} |"

    if mismatches:
        for item in mismatches:
            print(f"  РАСХОЖДЕНИЕ {item}")
        print("ОТКАЗ: таблица не переписана — режим post требует полного совпадения")
        return 1

    out: list[str] = []
    for line in lines:
        if ROW.match(line):
            cells = cells_of(line)
            if len(cells) == 6 and cells[0] in new_rows:
                out.append(new_rows.pop(cells[0]))
                continue
        out.append(line)
    if new_rows:
        last = max(i for i, line in enumerate(out) if ROW.match(line))
        out[last + 1 : last + 1] = list(new_rows.values())

    if args.mode == "post":
        now = datetime.datetime.now()
        # Каждый элемент — отдельная строка списка. Элементы, записанные
        # соседними строковыми литералами, Python склеивает, если после
        # закрывающей кавычки нет запятой, и документ получает
        # «…объявлен полным»),репозиторий https://…» без перевода строки.
        block = [
            f"**Публичный `main` на момент сверки:** `{head}`",
            (
                f"({now:%Y-%m-%d %H:%M} MSK, «этап И26 — китайский перевод README "
                "переведён целиком и объявлен полным»),"
            ),
            "репозиторий https://github.com/paulmann/RAGRAF, клон в песочнице",
            (
                f"`{args.clone or '%TEMP%\\ragraf-pub-i26'}` (`git clone`, затем\n"
                "`git fetch origin`, `git rev-parse origin/main`, `git archive origin/main`)."
            ),
        ]
        start = next((i for i, line in enumerate(out) if HEADER.match(line)), None)
        if start is None:
            print("ОТКАЗ: строка с головой публичного main не найдена")
            return 1
        end = next((i for i in range(start, len(out)) if HEADER_END.search(out[i])), None)
        if end is None:
            print("ОТКАЗ: конец блока заголовка не найден")
            return 1
        out[start : end + 1] = block

    result = "\n".join(out)
    import difflib

    changed = sum(
        1
        for line in difflib.unified_diff(lines, out, lineterm="", n=0)
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    )
    print(f"режим {args.mode}: строк таблицы {len(order)}, изменённых строк документа {changed}")
    if args.dry:
        print("--- первые изменённые строки ---")
        shown = 0
        for a, b in zip(lines, out):
            if a != b and shown < 8:
                print(f"- {a}\n+ {b}")
                shown += 1
        return 0
    DOC.write_bytes(result.encode("utf-8"))
    print(f"записано: {DOC} ({len(result.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
