#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка документов этапа И31: число проверок, адрес реестра, история.

Каждая замена обязана найтись ровно один раз — иначе скрипт падает и ничего не
пишет. Запуск: python patch_docs.py <живое дерево> [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
CHECK_ONLY = "--check" in sys.argv

REGISTRY_LINE = 3850


def replace_once(text: str, old: str, new: str, where: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{where}: образец найден {count} раз (ожидалось 1): {old[:80]!r}")
    return text.replace(old, new, 1)


CONTEXT = ROOT / "docs/AGENTS-context.md"
AGENTS = ROOT / "AGENTS.md"


def patch_context(text: str) -> str:
    text = replace_once(
        text,
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**38 проверок**,\n"
        "строка `checks:` в выводе; замер 27 октября 2026 после этапа И30:\n"
        "`checks: 38, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**39 проверок**,\n"
        "строка `checks:` в выводе; замер 27 октября 2026 после этапа И31:\n"
        "`checks: 39, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
        "раздел 11, абзац о числе проверок",
    )
    text = replace_once(
        text,
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 38`\n"
        "(замер 27 октября 2026, добавлена `Test-CommandBlocks` — блоки команд переводов\n"
        "сравниваются самой командой, а не только числом; перед ней тем же днём",
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 39`\n"
        "(замер 27 октября 2026, добавлена `Test-TableRows` — ячейки таблиц переводов\n"
        "сравниваются своим содержимым, а не только числом строк; перед ней в тот же\n"
        "день `Test-CommandBlocks` — блоки команд переводов\n"
        "сравниваются самой командой, а не только числом; перед ней тем же днём",
        "раздел 11, baseline",
    )
    text = replace_once(
        text,
        "`checks: 38, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3646`);",
        "`checks: 39, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        f"столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:{REGISTRY_LINE}`);",
        "раздел 11, адрес реестра",
    )
    text = replace_once(
        text,
        "\n\n## 12. Навык проекта: развёртывание и метки",
        HISTORY + "\n## 12. Навык проекта: развёртывание и метки",
        "раздел 11, вставка истории",
    )
    return text


HISTORY = """
**27 октября 2026, этап И31: ячейки таблиц переводов.** Тридцать девятая проверка
(`Test-TableRows`) закрывает последний слой той же природы, что и блоки команд:
содержимое ячейки. До неё таблица перевода проверялась ЧИСЛОМ строк —
`section_profile` в `tools/check_translations.py` (строка 193) считает строки
таблиц на каждый заголовок `##`, поэтому перевод, где ячейка `2.0 / 3.1` стала
`3,1 / 2,0`, а идентификатор операции `search` заменён переводом, проходил
зелёным. Замер до правки 27.10.2026: таблиц 8 в каждом из шести файлов,
содержательных строк 83, ячеек 197, столбцов от 2 до 6; расхождений защищённой
части 5 в четырёх переводах (ru 1, de 1, es 1, hi 1, zh 2).

Что сделано: разбор вынесен в `tools/check_table_rows.py`. Защищены обрамлённый
код, адрес ссылки, ЧИСЛА и число разделителей `<br>`; переводимый текст и строка
заголовка свободны — `Operation` → `Операция` правильный перевод, а
`search` → `поиск` в том же столбце находка. Числа сравниваются ЗНАЧЕНИЕМ
(`2,0` = `2.0`, `2 722` = `2722`) и НАБОРОМ внутри ячейки, а не
последовательностью: языки меняют порядок (`(12 of 13)` → `(13 में से 12)`), и
это замерено, а не предположено. Правило разбора, виды колонок и строгость
объявлены ДАННЫМИ (`docs/03_implementation/tables.json`), по всем языкам допуск
равен нулю, три исключения названы с причиной (переведённая подпись формата
ссылки `file:line` → `файл:строка`, `Datei:Zeile`, `archivo:línea`).

Граница названа в шапке инструмента и в отчёте о выпуске: смысл и правильность
ячейки не проверяются, отрисовка таблицы GitHub не воспроизводится (ширина `---`
не сравнивается), перенос внутри ячейки сверяется по числу `<br>`. Проверено
порчами в песочнице: заменённое число, удалённая строка таблицы, подменённый
идентификатор операции и подменённый адрес ссылки дают ровно по одной находке с
номером строки и обоими значениями; неиспользованное исключение — находка;
пустой вход — провал; тридцать пять свойств песочницы зелёные.

"""


def patch_agents(text: str) -> str:
    text = replace_once(
        text,
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**,\n"
        "`checks: 38` (замер 27.10.2026: добавлена `Test-CommandBlocks` — команды\n"
        "переводов, до неё `Test-TranslationAddresses` — адреса, `Test-ProseProfile` — проза;\n"
        "строка `checks: 38, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).\n"
        "Число проверок — это `$script:CheckFunctions.Count`\n"
        "(`tools/Invoke-ProjectDoctrine.ps1:3646`): читать его из строки результата.",
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**,\n"
        "`checks: 39` (замер 27.10.2026: добавлена `Test-TableRows` — ячейки таблиц\n"
        "переводов, до неё `Test-CommandBlocks` — команды переводов,\n"
        "`Test-TranslationAddresses` — адреса, `Test-ProseProfile` — проза;\n"
        "строка `checks: 39, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).\n"
        "Число проверок — это `$script:CheckFunctions.Count`\n"
        f"(`tools/Invoke-ProjectDoctrine.ps1:{REGISTRY_LINE}`): читать его из строки результата.",
        "раздел 10, baseline чекера",
    )
    return text


def main() -> int:
    pairs = [(CONTEXT, patch_context), (AGENTS, patch_agents)]
    payload: list[tuple[Path, str]] = []
    for path, patcher in pairs:
        original = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        payload.append((path, patcher(original)))
    for path, text in payload:
        print(f"{path}: {len(text.splitlines())} строк — готово")
    if CHECK_ONLY:
        print("режим проверки: файлы не записаны")
        return 0
    for path, text in payload:
        path.write_text(text, encoding="utf-8", newline="\n")
        data = path.read_bytes()
        print(f"{path.name}: BOM={data[:3] == b'\xef\xbb\xbf'}, CRLF={b'\r\n' in data}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
