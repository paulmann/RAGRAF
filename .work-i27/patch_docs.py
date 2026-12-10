#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Документы этапа И27: 35-я проверка, её история и граница.

Каждая замена проверяется на единственное совпадение; файл переписывается в LF
без BOM. Отдельно проверяется бюджет инструкций агента: AGENTS.md обязан остаться
меньше заявленных 65 536 байт, иначе Test-DocumentedNumbers валит прогон.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\AutoClaw\RAGRAF")

AGENTS = "AGENTS.md"
CONTEXT = "docs/AGENTS-context.md"
HARNESS = "docs/03_implementation/HARNESS_INTEGRATION.md"
SOURCES = "docs/03_implementation/RELEASE-SOURCES.md"

EDITS: list[tuple[str, str, str]] = [
    # --- AGENTS.md: baseline 34 -> 35 и адрес реестра ---
    (
        AGENTS,
        "`checks: 34` (замер 27 октября 2026, добавлена проверка `Test-RagrafIgnored`:\n"
        "`.ragraf` не попадает в git; строка\n"
        "`checks: 34, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число\n"
        "проверок — это `$script:CheckFunctions.Count`\n"
        "(`tools/Invoke-ProjectDoctrine.ps1:3055`): читать его из строки результата, а не\n"
        "из текста ниже.",
        "`checks: 35` (замер 27 октября 2026, добавлена проверка `Test-Glossary`: терминология\n"
        "переводов объявлена данными и подтверждается вхождениями; перед ней тем же днём —\n"
        "`Test-RagrafIgnored`: `.ragraf` не попадает в git; строка\n"
        "`checks: 35, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число\n"
        "проверок — это `$script:CheckFunctions.Count`\n"
        "(`tools/Invoke-ProjectDoctrine.ps1:3168`): читать его из строки результата, а не\n"
        "из текста ниже.",
    ),
    # --- docs/AGENTS-context.md, раздел 11: baseline ---
    (
        CONTEXT,
        "`checks: 34`\n"
        "(замер 27 октября 2026, добавлена `Test-RagrafIgnored` — `.ragraf` не попадает в git: строка\n"
        "`checks: 34, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3055`);",
        "`checks: 35`\n"
        "(замер 27 октября 2026, добавлена `Test-Glossary` — терминология переводов объявлена данными;"
        " перед ней тем же днём `Test-RagrafIgnored` — `.ragraf` не попадает в git: строка\n"
        "`checks: 35, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3168`);",
    ),
    # --- docs/AGENTS-context.md, раздел 7: число проверок и описание новой ---
    (
        CONTEXT,
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**33 проверки**,\n"
        "строка `checks:` в выводе; замер 27 октября 2026 после этапа И21:\n"
        "`checks: 33, errors: 0, warnings: 0, Result: PASS`).",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**35 проверок**,\n"
        "строка `checks:` в выводе; замер 27 октября 2026 после этапа И27:\n"
        "`checks: 35, errors: 0, warnings: 0, Result: PASS`).",
    ),
    (
        CONTEXT,
        "частичный — нести свой признак и перечень недостающего; ссылки ведут в поставку\n"
        "(`tools/check_translations.py`, 185 свойств).",
        "частичный — нести свой признак и перечень недостающего; ссылки ведут в поставку\n"
        "(`tools/check_translations.py`, 185 свойств); `Test-Glossary`: терминология объявлена\n"
        "ДАННЫМИ (`docs/03_implementation/glossary.json`) и подтверждается ВХОЖДЕНИЯМИ —\n"
        "термин основного документа назван в каждом переводе одним из разрешённых слов,\n"
        "канонический вариант не вытеснен синонимом, обязательный термин назван вообще, а\n"
        "одно слово перевода не обозначает два разных понятия (`tools/check_glossary.py`;\n"
        "число наблюдений печатает сам инструмент).",
    ),
    # --- история проверок: запись этапа И27 ---
    (
        CONTEXT,
        "---\n\n## 12. Навык проекта: развёртывание и метки",
        "**27 октября 2026, этап И27: терминология переводов.** Тридцать пятая проверка\n"
        "(`Test-Glossary`) закрывает то, чего не видела ни одна прежняя: `check_translations`\n"
        "подтверждал, что переводы полные, и честно называл свою границу — «полный» означало\n"
        "«приведён к текущему продукту и подтверждён структурой, ссылками и числами», а не\n"
        "«переведён без потерь». Слово при этом не сторожил никто, и термин расходился молча.\n"
        "Замер до правки (пять переводов, один и тот же термин `stale`): ru — «отставший\n"
        "индекс» в шаге установки против «устаревшая строка» ниже в том же файле; de —\n"
        "«zurückgebliebener Index» против «veraltete Zeile»; es — «índice atrasado» (отставание\n"
        "по времени) и «línea atrasada» там, где речь о состоянии факта; zh — «过期» (истёк\n"
        "срок) и «过时» (устарел) для одного понятия; hi и подтверждённый вариант ru — одно\n"
        "слово в обоих местах. Подмена слова на синоним проходила зелёной.\n\n"
        "Что сделано: объявление терминов вынесено в данные\n"
        "(`docs/03_implementation/glossary.json`: семь терминов — `corpus`, `degraded`,\n"
        "`slice`, `stale`, `provenance`, `break-even`, `delivery`; по языку список допустимых\n"
        "переводов, первый канонический; `required` только там, где термин называет операцию,\n"
        "режим или объект продукта). Проверка `tools/check_glossary.py` считает вхождения:\n"
        "канонический вариант обязан встречаться не реже синонимов, обязательный термин — быть\n"
        "названным, а одно слово не может быть каноническим для двух терминов (обратный\n"
        "дрейф, когда одно слово обозначает два понятия). Пять расхождений приведены к\n"
        "каноническому варианту правкой ОДНОГО слова в каждом месте, а не переписыванием\n"
        "абзацев. Граница названа в шапке инструмента: проверяется слово, а не смысл фразы —\n"
        "пропущенное при сохранённой структуре раздела предложение не видно и здесь.\n\n"
        "---\n\n## 12. Навык проекта: развёртывание и метки",
    ),
    # --- HARNESS_INTEGRATION: число проверок чекера ---
    (
        HARNESS,
        "фасад — 54 операции, CLI — 21 подкоманда; чекер — 33 проверки.",
        "фасад — 54 операции, CLI — 21 подкоманда; чекер — 35 проверок.",
    ),
]


def main() -> int:
    problems: list[str] = []
    for relative, old, new in EDITS:
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"нет {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        hits = text.count(old)
        if hits != 1:
            problems.append(f"{relative}: анкор встречается {hits} раз(а), а должен ровно один")
            continue
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
        print(f"[ok] {relative}: замена применена ({len(old)} -> {len(new)} символов)")

    agents = ROOT / AGENTS
    size = agents.stat().st_size if agents.is_file() else 0
    print(f"бюджет AGENTS.md: {size} байт из 65536")
    if size > 65536:
        problems.append(f"AGENTS.md занимает {size} байт — больше заявленного бюджета 65536")

    if problems:
        for problem in problems:
            print(f"[FAIL] {problem}")
        return 1
    print("документы обновлены")
    return 0


if __name__ == "__main__":
    sys.exit(main())
