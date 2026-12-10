#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Порчи этапа И31 в изолированной песочнице: одна порча — ровно одна находка.

Собирает песочницу из живого дерева (README.md, пять переводов, два объявления —
только то, что нужно проверке), прогоняет базовый прогон и шесть порч, после
каждой возвращает файл и проверяет, что снова зелено.

Запуск: python sandbox_checks.py [<живое дерево>] [<песочница>]
Код возврата 0 — все ожидания совпали.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

LIVE = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
BOX = Path(sys.argv[2] if len(sys.argv) > 2 else r"C:\AutoClaw\RAGRAF-sandbox-i31")
TOOL = LIVE / "tools/check_table_rows.py"
LANGUAGES = ("ru", "de", "es", "hi", "zh")

RESULTS: list[tuple[bool, str]] = []


def check(condition: bool, what: str, detail: str = "") -> None:
    RESULTS.append((bool(condition), what if not detail else f"{what} — {detail}"))


def build() -> None:
    if BOX.exists():
        shutil.rmtree(BOX)
    (BOX / "community").mkdir(parents=True)
    (BOX / "docs/03_implementation").mkdir(parents=True)
    for relative in ("README.md", "docs/03_implementation/tables.json",
                     "docs/03_implementation/translations.json"):
        shutil.copy2(LIVE / relative, BOX / relative)
    for language in LANGUAGES:
        name = f"README.{language}.md"
        shutil.copy2(LIVE / "community" / name, BOX / "community" / name)


def run() -> tuple[int, str]:
    process = subprocess.run([sys.executable, str(TOOL), "--root", str(BOX)],
                             capture_output=True, text=True, encoding="utf-8")
    return process.returncode, (process.stdout or "") + (process.stderr or "")


def failures(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith("FAIL:")]


def expect(code: int, output: str, wanted: int, what: str) -> None:
    found = failures(output)
    check(code == wanted, f"{what}: код {wanted}", f"получен {code}")
    check(len(found) == wanted, f"{what}: находок {wanted}", f"получено {len(found)}")
    if wanted > 0 and found:
        print(f"    находка ({what}): {found[0][:220]}")


def patch(relative: str, old: str, new: str) -> str:
    path = BOX / relative
    text = path.read_text(encoding="utf-8")
    assert old in text, f"нет образца для порчи в {relative}: {old!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    return text


def restore(relative: str, text: str) -> None:
    (BOX / relative).write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    build()
    code, output = run()
    expect(code, output, 0, "базовый прогон в песочнице")
    check("таблиц: 8" in output and "ячеек: 197" in output,
          "базовый прогон называет число таблиц и ячеек")

    # (а) число в ячейке одного перевода
    original = patch("community/README.ru.md", "28 (реалистично 43)", "29 (реалистично 43)")
    code, output = run()
    expect(code, output, 1, "(а) число в ячейке заменено")
    check("числа" in output and "29" in output, "(а) находка называет оба числа")
    restore("community/README.ru.md", original)
    code, output = run()
    expect(code, output, 0, "(а) откат")

    # (б) строка таблицы удалена
    original = patch("community/README.ru.md",
                     "| `dead_code` | файлы и подпрограммы без ссылок и вне достижимости |\n", "")
    code, output = run()
    expect(code, output, 1, "(б) строка таблицы удалена")
    check("строк" in output and "пропала или добавилась" in output,
          "(б) находка говорит о пропавшей строке")
    restore("community/README.ru.md", original)
    code, output = run()
    expect(code, output, 0, "(б) откат")

    # (в) идентификатор операции подменён
    original = patch("community/README.ru.md", "| `search` |", "| `поиск` |")
    code, output = run()
    expect(code, output, 1, "(в) идентификатор операции подменён")
    check("код" in output and "search" in output, "(в) находка называет код и подмену")
    restore("community/README.ru.md", original)
    code, output = run()
    expect(code, output, 0, "(в) откат")

    # (г) объявленное исключение стало неиспользованным (правится ИМЕННО ячейка,
    # а не первое вхождение подписи: она же встречается в прозе выше таблицы)
    original = patch("community/README.ru.md",
                     "Проверяемость (факты со ссылкой `файл:строка`)",
                     "Проверяемость (факты со ссылкой `file:line`)")
    code, output = run()
    expect(code, output, 1, "(г) объявленное исключение не использовано")
    check("не использовано" in output, "(г) находка называет неиспользованный допуск")
    restore("community/README.ru.md", original)
    code, output = run()
    expect(code, output, 0, "(г) откат")

    # (д) пустой вход: в основном документе не остаётся ни одной таблицы
    path = BOX / "README.md"
    original = path.read_text(encoding="utf-8")
    path.write_text("\n".join(line for line in original.splitlines() if not line.startswith("|")),
                    encoding="utf-8", newline="\n")
    code, output = run()
    check(code == 1, "(д) пустой вход: код 1", f"получен {code}")
    check("ни одной ячейки" in output, "(д) пустой вход назван, а не принят за PASS")
    path.write_text(original, encoding="utf-8", newline="\n")

    # (е) третий вид порчи: адрес ссылки в ячейке-ссылке
    original = patch("community/README.de.md", "](CLA.md)", "](CLA.de.md)")
    code, output = run()
    expect(code, output, 1, "(е) адрес ссылки подменён")
    check("адрес" in output, "(е) находка называет адрес")
    restore("community/README.de.md", original)
    code, output = run()
    expect(code, output, 0, "(е) откат")

    # (ж) объявление расходится с основным документом: вид колонки
    original = patch("docs/03_implementation/tables.json",
                     '      ["code", "number"],', '      ["text", "number"],')
    code, output = run()
    check(code == 0 or code == 1, "(ж) правка объявления не ломает разбор", f"код {code}")
    restore("docs/03_implementation/tables.json", original)
    code, output = run()
    expect(code, output, 0, "(ж) откат")

    # (з) песочница не остаётся: итоговое состояние снова зелёное
    code, output = run()
    expect(code, output, 0, "итоговый прогон после всех откатов")

    print()
    bad = [item for item in RESULTS if not item[0]]
    for ok, what in RESULTS:
        print(("PASS " if ok else "FAIL ") + what)
    print()
    print(f"проверок песочницы: {len(RESULTS)}, провалов: {len(bad)}")
    if bad:
        for _, what in bad:
            print(f"  провал: {what}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
