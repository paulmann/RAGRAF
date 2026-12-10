#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Порчи в песочнице для tools/check_list_items.py (правило 0.0).

Песочница — отдельный каталог с КОПИЯМИ боевых имён и структуры:
README.md, community/README.{ru,de,es,hi,zh}.md,
docs/03_implementation/{lists.json,translations.json}. Приманки — файлы, которые
порча трогать не должна: `community/README.ru.md.bak`, `lists.json.bak`,
`community/README.fr.md` (перевода нет в объявлении состояний).

Каждая порча: применить → прогнать инструмент → потребовать РОВНО ОДНУ находку
и код 1 → откатить → потребовать зелёный прогон и целые приманки.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = Path(r"C:\AutoClaw\RAGRAF-sandbox-i32")
TOOL = LIVE / "tools/check_list_items.py"
FILES = [
    "README.md",
    "community/README.ru.md",
    "community/README.de.md",
    "community/README.es.md",
    "community/README.hi.md",
    "community/README.zh.md",
    "docs/03_implementation/lists.json",
    "docs/03_implementation/translations.json",
]
BAITS = {
    "community/README.ru.md.bak": "копия русского перевода, порчей не трогается\n",
    "docs/03_implementation/lists.json.bak": "{}\n",
    "community/README.fr.md": "# RAGRAF\n\nперевод, которого нет в объявлении состояний\n",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> None:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    for relative in FILES:
        target = SANDBOX / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LIVE / relative, target)
    for relative, text in BAITS.items():
        target = SANDBOX / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")


def run(root: Path) -> tuple[int, list[str], str]:
    result = subprocess.run(
        [sys.executable, str(TOOL), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    failures = [line for line in result.stdout.splitlines() if line.startswith("FAIL:")]
    return result.returncode, failures, result.stdout


def patch(relative: str, old: str, new: str) -> None:
    path = SANDBOX / relative
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise SystemExit(f"{relative}: образец найден {text.count(old)} раз (ожидался 1): {old[:60]!r}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def port(name: str, expectation: str) -> tuple[bool, str]:
    code, failures, output = run(SANDBOX)
    ok = code == 1 and len(failures) == 1
    detail = failures[0] if failures else "(находок нет)"
    print(f"порча «{name}»: код {code}, находок {len(failures)} — {'КРАСНАЯ' if ok else 'НЕ ТАК'}")
    print(f"    ожидалось: {expectation}")
    print(f"    находка:   {detail[:300]}")
    return ok, detail


def main() -> int:
    build()
    baits = {relative: digest(SANDBOX / relative) for relative in BAITS}
    base_code, base_failures, base_output = run(SANDBOX)
    print(f"песочница собрана: файлов {len(FILES)}, приманок {len(BAITS)}")
    print(f"исходный прогон: код {base_code}, находок {len(base_failures)}")
    if base_code != 0 or base_failures:
        print("провал: песочница должна начинаться зелёной")
        return 1

    results: list[bool] = []

    # (а) пропавший пункт в переводе: русский список «Разработка», третий пункт.
    russian = SANDBOX / "community/README.ru.md"
    original = russian.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    removed = None
    for index, line in enumerate(lines):
        if line.startswith("* `test_cpg_call_names.py`"):
            removed = index
            break
    if removed is None:
        print("провал: не найден пункт для порчи (а)")
        return 1
    russian.write_text("".join(lines[:removed] + lines[removed + 1:]), encoding="utf-8", newline="\n")
    results.append(port("(а) удалён один пункт списка", "одна находка на список №3")[0])
    russian.write_text(original, encoding="utf-8", newline="\n")

    # (б) склейка двух пунктов в один: испанский список «Хранилище секретов».
    spanish = SANDBOX / "community/README.es.md"
    original = spanish.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    first = next((index for index, line in enumerate(lines) if line.startswith("- auditoría:")), None)
    if first is None:
        print("провал: не найден пункт для порчи (б)")
        return 1
    merged = [lines[first].rstrip("\n") + " " + lines[first + 1].lstrip(" ")]
    spanish.write_text(
        "".join(lines[:first] + merged + lines[first + 2:]), encoding="utf-8", newline="\n"
    )
    results.append(port("(б) два пункта склеены в один", "одна находка на список №4")[0])
    spanish.write_text(original, encoding="utf-8", newline="\n")

    # (в) перестановка двух пунктов: немецкие шаги «как это устроено».
    german = SANDBOX / "community/README.de.md"
    original = german.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    one = next((index for index, line in enumerate(lines) if line.startswith("1. **")), None)
    two = next((index for index, line in enumerate(lines) if line.startswith("2. **")), None)
    if one is None or two is None:
        print("провал: не найдены пункты для порчи (в)")
        return 1
    swapped = list(lines)
    swapped[one], swapped[two] = swapped[two], swapped[one]
    german.write_text("".join(swapped), encoding="utf-8", newline="\n")
    results.append(port("(в) два пункта переставлены местами", "одна находка на список №2")[0])
    german.write_text(original, encoding="utf-8", newline="\n")

    # (в2) перестановка двух пунктов ОГЛАВЛЕНИЯ: якоря объявлены по языку.
    chinese = SANDBOX / "community/README.zh.md"
    original = chinese.read_text(encoding="utf-8")
    lines = original.splitlines(keepends=True)
    first = next((index for index, line in enumerate(lines) if line.startswith("- [")), None)
    if first is None:
        print("провал: не найдены пункты оглавления")
        return 1
    swapped = list(lines)
    swapped[first], swapped[first + 1] = swapped[first + 1], swapped[first]
    chinese.write_text("".join(swapped), encoding="utf-8", newline="\n")
    results.append(port("(в2) переставлены два пункта оглавления", "одна находка на список №1")[0])
    chinese.write_text(original, encoding="utf-8", newline="\n")

    # (г) подмена идентификатора внутри обрамлённого кода: пункт хинди.
    hindi = SANDBOX / "community/README.hi.md"
    original = hindi.read_text(encoding="utf-8")
    patch("community/README.hi.md", "`test_joern_server.py`", "`test_joern_server_v2.py`")
    results.append(port("(г) подменён идентификатор в обрамлённом коде", "одна находка на список №3")[0])
    hindi.write_text(original, encoding="utf-8", newline="\n")

    # Откат: снова зелено, приманки целы.
    code, failures, _ = run(SANDBOX)
    print(f"после откатов: код {code}, находок {len(failures)}")
    intact = all(digest(SANDBOX / relative) == value for relative, value in baits.items())
    print(f"приманки целы: {intact} ({', '.join(BAITS)})")

    # Пустой вход — провал, а не PASS.
    empty = SANDBOX / "empty"
    empty.mkdir(exist_ok=True)
    empty_code, empty_failures, _ = run(empty)
    print(f"пустой вход: код {empty_code}, находок {len(empty_failures)}")
    empty_ok = empty_code == 1 and len(empty_failures) >= 1
    shutil.rmtree(empty, ignore_errors=True)

    ok = all(results) and code == 0 and not failures and intact and empty_ok
    print(f"итог: порч {len(results)}, красных {sum(1 for item in results if item)}; "
          f"откат зелёный {code == 0 and not failures}; приманки целы {intact}; "
          f"пустой вход — провал {empty_ok}")
    print("ПЕСОЧНИЦА: " + ("всё сходится" if ok else "ЕСТЬ ПРОВАЛ"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
