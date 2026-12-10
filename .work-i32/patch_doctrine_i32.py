#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вставка 40-й проверки в чекер конвенций и приведение чисел в документах.

Что делает:
  1. tools/Invoke-ProjectDoctrine.ps1 — шапка (39 → 40 проверок) и абзац о
     проверке пунктов списков;
  2. туда же — функция Test-ListItems перед реестром и запись в реестре;
  3. AGENTS.md и docs/AGENTS-context.md — `checks: 39` → `checks: 40`,
     `**39 проверок**` → `**40 проверок**`, имя новой проверки в перечне
     последних добавленных;
  4. оба документа — номер строки реестра `:3856` на новый (проверка
     ссылок «файл:строка» требует, чтобы номер вёл в строку реестра).

Запуск: python patch_doctrine_i32.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv
FUNCTION = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i32\staging\doctrine\test_list_items.ps1.txt")

REPORT_ANCHOR = "\n.PARAMETER ProjectRoot"
REPORT_NOTE = """    27.10.2026 добавлена проверка пунктов списков переводов (Test-ListItems):
    сравниваются САМИ ПУНКТЫ в том же порядке — позиция, отступ, вид и номер
    маркера, обрамлённый код, адреса ссылок, числа (значением) и число
    разделителей `<br>`, — а не только число пунктов в разделе, которое считал
    section_profile в tools/check_translations.py. Пропавший пункт при совпавшем
    числе виден только так, склейка двух пунктов видна по числу. Якоря оглавления
    сверить с README.md нельзя (заголовки переведены), поэтому они объявлены по
    языку и сверяются ПОЗИЦИЕЙ. Правило разбора, виды пунктов и строгость
    объявлены ДАННЫМИ (docs/03_implementation/lists.json). Граница названа и
    здесь: смысл пункта не проверяется, отрисовка списка GitHub не
    воспроизводится, а куда ведёт якорь оглавления — предмет следующего слоя.

"""

REGISTRY_ANCHOR = "\n$script:CheckFunctions = @(\n"
REGISTRY_ENTRY_ANCHOR = "    'Test-TableRows'\n"


def registry_line(text: str) -> int:
    for number, line in enumerate(text.split("\n"), 1):
        if line.startswith("$script:CheckFunctions = @("):
            return number
    raise SystemExit("не найдена строка реестра")


def main() -> int:
    doctrine_path = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
    text = doctrine_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if "Test-ListItems" in text:
        print("проверка уже вставлена — правка не нужна")
        return 1

    if text.count(REPORT_ANCHOR) != 1:
        raise SystemExit("якорь шапки найден не один раз")
    if text.count(REGISTRY_ANCHOR) != 1:
        raise SystemExit("якорь реестра найден не один раз")
    if text.count(REGISTRY_ENTRY_ANCHOR) != 1:
        raise SystemExit("запись 'Test-TableRows' в реестре найдена не один раз")
    if text.count("    39 проверок — ровно столько") != 1:
        raise SystemExit("строка «39 проверок» в шапке найдена не один раз")

    text = text.replace("    39 проверок — ровно столько", "    40 проверок — ровно столько", 1)
    text = text.replace(REPORT_ANCHOR, REPORT_NOTE + REPORT_ANCHOR.lstrip("\n"), 1)

    function = FUNCTION.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    if not function.endswith("\n\n"):
        function = function.rstrip("\n") + "\n\n"
    text = text.replace(REGISTRY_ANCHOR, function + REGISTRY_ANCHOR.lstrip("\n"), 1)
    text = text.replace(REGISTRY_ENTRY_ANCHOR, REGISTRY_ENTRY_ANCHOR + "    'Test-ListItems'\n", 1)

    line = registry_line(text)
    print(f"новая строка реестра: {line}")

    documents = {
        "AGENTS.md": [
            ("`checks: 39` (27.10.2026: добавлена `Test-TableRows` — ячейки таблиц переводов;\n"
             "до неё `Test-CommandBlocks`, `Test-TranslationAddresses`, `Test-ProseProfile`;\n"
             "строка `checks: 39, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).",
             "`checks: 40` (27.10.2026: добавлена `Test-ListItems` — пункты списков переводов;\n"
             "до неё `Test-TableRows` — ячейки таблиц, `Test-CommandBlocks`,\n"
             "`Test-TranslationAddresses`, `Test-ProseProfile`;\n"
             "строка `checks: 40, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`)."),
            ("`tools/Invoke-ProjectDoctrine.ps1:3856`", f"`tools/Invoke-ProjectDoctrine.ps1:{line}`"),
        ],
        "docs/AGENTS-context.md": [
            ("(**39 проверок**,", "(**40 проверок**,"),
            ("`checks: 39, errors: 0, warnings: 0, Result: PASS`", "`checks: 40, errors: 0, warnings: 0, Result: PASS`"),
            ("`checks: 39`\n(замер 27 октября 2026", "`checks: 40`\n(замер 27 октября 2026"),
            ("`checks: 39, errors: 0, warnings: 0, not-applicable: 0`", "`checks: 40, errors: 0, warnings: 0, not-applicable: 0`"),
            ("(замер 27 октября 2026, добавлена `Test-TableRows` — ячейки таблиц переводов\n"
             "сравниваются своим содержимым, а не только числом строк; перед ней в тот же\n"
             "день",
             "(замер 27 октября 2026, добавлена `Test-ListItems` — пункты списков переводов\n"
             "сравниваются сами, по позициям, а не только по числу в разделе; перед ней\n"
             "в тот же день `Test-TableRows` — ячейки таблиц сравниваются своим\n"
             "содержимым, а не только числом строк; перед ней тем же днём"),
            ("(`tools/Invoke-ProjectDoctrine.ps1:3856`)", f"(`tools/Invoke-ProjectDoctrine.ps1:{line}`)"),
        ],
    }

    payload: list[tuple[Path, str]] = [(doctrine_path, text)]
    for relative, replacements in documents.items():
        document_path = ROOT / relative
        document = document_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        for old, new in replacements:
            count = document.count(old)
            if count != 1:
                raise SystemExit(f"{relative}: образец найден {count} раз (ожидался 1): {old[:70]!r}")
            document = document.replace(old, new, 1)
        payload.append((document_path, document))
        print(f"{relative}: замен {len(replacements)}")

    # Приведение к единому виду: 39 не должно остаться там, где речь о числе проверок.
    leftovers = []
    for path, content in payload:
        for number, line_text in enumerate(content.split("\n"), 1):
            if "39" in line_text and ("проверк" in line_text or "checks:" in line_text):
                leftovers.append(f"{path.name}:{number}: {line_text.strip()[:120]}")
    for item in leftovers:
        print(f"осталось «39»: {item}")

    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0 if not leftovers else 1

    for path, content in payload:
        path.write_text(content, encoding="utf-8", newline="\n")
        data = path.read_bytes()
        print(f"записано: {path} — {len(data)} байт, "
              f"BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0 if not leftovers else 1


if __name__ == "__main__":
    sys.exit(main())
