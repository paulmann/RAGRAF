#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правки документов этапа И30: AGENTS.md, AGENTS-context.md, check_bom_crlf.py."""
from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")

EDITS: list[tuple[str, str, str, str]] = []


def add(relative: str, old: str, new: str, label: str) -> None:
    EDITS.append((relative, old, new, label))


# --- AGENTS.md: число проверок, имя новой проверки, ссылка на реестр -----------
add(
    "AGENTS.md",
    "`checks: 37` (замер 27.10.2026: добавлена `Test-TranslationAddresses` — адреса\n"
    "переводов, до неё `Test-ProseProfile` — проза, `Test-Glossary` — терминология;\n"
    "строка `checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).\n"
    "Число проверок — это `$script:CheckFunctions.Count`\n"
    "(`tools/Invoke-ProjectDoctrine.ps1:3470`): читать его из строки результата.",
    "`checks: 38` (замер 27.10.2026: добавлена `Test-CommandBlocks` — команды\n"
    "переводов, до неё `Test-TranslationAddresses` — адреса, `Test-ProseProfile` — проза;\n"
    "строка `checks: 38, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).\n"
    "Число проверок — это `$script:CheckFunctions.Count`\n"
    "(`tools/Invoke-ProjectDoctrine.ps1:3646`): читать его из строки результата.",
    "AGENTS.md §10 baseline",
)

# --- AGENTS-context.md: число проверок в перечне инструментов ------------------
add(
    "docs/AGENTS-context.md",
    "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**37 проверок**,\n"
    "строка `checks:` в выводе; замер 27 октября 2026 после этапа И28:\n"
    "`checks: 37, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
    "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**38 проверок**,\n"
    "строка `checks:` в выводе; замер 27 октября 2026 после этапа И30:\n"
    "`checks: 38, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
    "AGENTS-context.md перечень проверок",
)

# --- AGENTS-context.md §11: baseline и ссылка на реестр -----------------------
add(
    "docs/AGENTS-context.md",
    "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 37`\n"
    "(замер 27 октября 2026, добавлена `Test-TranslationAddresses` — внешние адреса и\n"
    "якоря переводов поимённо; перед ней тем же днём `Test-ProseProfile` — проза\n"
    "переводов считается раздел за разделом, а до неё `Test-Glossary` — терминология\n"
    "переводов объявлена данными и `Test-RagrafIgnored` — `.ragraf` не попадает в git:\n"
    "строка\n"
    "`checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
    "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3470`);",
    "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 38`\n"
    "(замер 27 октября 2026, добавлена `Test-CommandBlocks` — блоки команд переводов\n"
    "сравниваются самой командой, а не только числом; перед ней тем же днём\n"
    "`Test-TranslationAddresses` — внешние адреса и\n"
    "якоря переводов поимённо, `Test-ProseProfile` — проза\n"
    "переводов считается раздел за разделом, `Test-Glossary` — терминология\n"
    "переводов объявлена данными и `Test-RagrafIgnored` — `.ragraf` не попадает в git:\n"
    "строка\n"
    "`checks: 38, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
    "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3646`);",
    "AGENTS-context.md §11 baseline",
)

# --- AGENTS-context.md §11: запись истории этапа И30 --------------------------
add(
    "docs/AGENTS-context.md",
    "владельца, названное числом в данных.\n\n\n## 12. Навык проекта: развёртывание и метки",
    "владельца, названное числом в данных.\n"
    "\n"
    "**27 октября 2026, этап И30: блоки команд переводов.** Тридцать восьмая проверка\n"
    "(`Test-CommandBlocks`) закрывает последний слой той же природы: до неё блок команд\n"
    "перевода проверялся ЧИСЛОМ. `section_profile` в `tools/check_translations.py`\n"
    "(строка 193) считает блоки команд и строки таблиц на каждый заголовок `##`,\n"
    "поэтому перевод, где в команде `ragraf -p <config> query search \"reindex latency\"`\n"
    "строка запроса переведена, а подстановка `-p <config>` заменена на `-p <конфиг>`,\n"
    "проходил зелёным: блок на месте, строк столько же. Замер до правки 27.10.2026:\n"
    "15 расхождений в трёх переводах — русский 13, немецкий 1, испанский 1; хинди и\n"
    "китайский 0. Свойство не выполнялось, и заметить это было нечем.\n"
    "\n"
    "Что сделано: разбор вынесен в `tools/check_command_blocks.py`. Команда — вся\n"
    "непустая строка, кроме начинающейся с `#`, но сравнивается её часть до первого\n"
    "`#`, которому предшествует пробел: хвостовой комментарий переводится вместе с\n"
    "остальным текстом и находкой не считается. Комментарии внутри блоков переводить\n"
    "можно и нужно — они не часть команды. Строка, оканчивающаяся обратным слешем,\n"
    "склеивается со следующей и сравнивается как одна команда. Правило разбора,\n"
    "языки ограждения, допуск и перечень исключений объявлены ДАННЫМИ\n"
    "(`docs/03_implementation/commands.json`), по всем языкам допуск равен нулю и снят\n"
    "замером. Тексты приведены к допуску правкой, а не допуском: подстановка в команде\n"
    "не переводится (13 строк русского), переведённый аргумент поискового запроса\n"
    "возвращён к исходному тексту в трёх переводах. Допуск «переводить аргумент\n"
    "запроса» был бы широким и спрятал бы подмену самой команды.\n"
    "\n"
    "Граница названа в шапке инструмента и в отчёте о выпуске: смысл команды и её\n"
    "выполнимость не проверяются — запуска команд у проверки нет; проверяется\n"
    "совпадение ТЕКСТА. Проверено порчами в песочнице: переставленный параметр,\n"
    "удалённая строка команды и переведённая подстановка дают ровно по одной находке\n"
    "с номером строки и обоими текстами; переведённый хвостовой комментарий находкой\n"
    "не становится; неиспользованное исключение — находка; пустой вход — провал.\n"
    "\n"
    "\n## 12. Навык проекта: развёртывание и метки",
    "AGENTS-context.md §11 запись И30",
)

# --- check_bom_crlf.py: два новых файла в штатную очистку ---------------------
add(
    "tools/check_bom_crlf.py",
    "    \"docs/03_implementation/addresses.json\",\n"
    "    \"tools/check_document_addresses.py\",\n"
    "]",
    "    \"docs/03_implementation/addresses.json\",\n"
    "    \"tools/check_document_addresses.py\",\n"
    "    # Блоки команд переводов (этап И30, 27.10.2026): объявление правила разбора и\n"
    "    # сама проверка. Причина та же и измерена дважды: файл, которого нет в этом\n"
    "    # списке, гигиеной не осматривается, и проверка о нём молчит.\n"
    "    \"docs/03_implementation/commands.json\",\n"
    "    \"tools/check_command_blocks.py\",\n"
    "]",
    "check_bom_crlf.py список гигиены",
)


def main() -> int:
    apply = "--apply" in sys.argv
    changes: dict[str, str] = {}
    for relative, old, new, label in EDITS:
        path = LIVE / relative
        text = changes.get(relative)
        if text is None:
            text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            print(f"ПРОВАЛ {label}: якорь встречается {text.count(old)} раз в {relative}")
            return 1
        text = text.replace(old, new, 1)
        changes[relative] = text
        print(f"ok {label}: {relative} +{len(new) - len(old)} байт")
    for relative, text in changes.items():
        path = LIVE / relative
        print(f"{relative}: было {path.stat().st_size} байт, станет {len(text.encode('utf-8'))} байт")
    if not apply:
        print("сухой прогон (добавьте --apply)")
        return 0
    for relative, text in changes.items():
        (LIVE / relative).write_text(text, encoding="utf-8", newline="")
        print(f"записано: {relative}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
