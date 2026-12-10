# -*- coding: utf-8 -*-
"""Этап И21, шаг 3: число проверок 32 → 33 и сдвинутая ссылка на строку реестра.

Каждая замена — точная и с проверкой числа вхождений: массовых замен по
шаблону нет. Записи с явным LF (§6).

Запуск: python stage-i21/apply_numbers.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
from pathlib import Path

REPLACEMENTS: tuple[tuple[str, str, str], ...] = (
    (
        "AGENTS.md",
        "`checks: 32` (замер 26 октября 2026, добавлена проверка документов единственной\n"
        "поставки — этап И17; строка\n"
        "`checks: 32, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число\n"
        "проверок — это `$script:CheckFunctions.Count`\n"
        "(`tools/Invoke-ProjectDoctrine.ps1:2878`): читать его из строки результата, а не\n"
        "из текста ниже.",
        "`checks: 33` (замер 27 октября 2026, добавлена проверка состояния переводов\n"
        "README — этап И21; строка\n"
        "`checks: 33, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число\n"
        "проверок — это `$script:CheckFunctions.Count`\n"
        "(`tools/Invoke-ProjectDoctrine.ps1:2980`): читать его из строки результата, а не\n"
        "из текста ниже.",
    ),
    (
        "docs/AGENTS-context.md",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**32 проверки**,\n"
        "строка `checks:` в выводе; замер 25 октября 2026 после этапа И13:\n"
        "`checks: 32, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**33 проверки**,\n"
        "строка `checks:` в выводе; замер 27 октября 2026 после этапа И21:\n"
        "`checks: 33, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
    ),
    (
        "docs/AGENTS-context.md",
        "файлов — подмена байта ловится в каждом документе\n"
        "(`tests/test_offline_attest.py`, 78 свойств).",
        "файлов — подмена байта ловится в каждом документе\n"
        "(`tests/test_offline_attest.py`, 78 свойств); `Test-TranslationStates`: состояние\n"
        "каждого перевода README объявлено и подтверждается — зеркало равно основному\n"
        "документу плюс пять строк шапки, частичный перевод называет недостающее, ссылки\n"
        "ведут в поставку (`tools/check_translations.py`, 169 свойств).",
    ),
    (
        "docs/AGENTS-context.md",
        "`checks: 31`\n"
        "(замер 25 октября 2026, после этапа И13: строка\n"
        "`checks: 31, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:2878`);",
        "`checks: 33`\n"
        "(замер 27 октября 2026, после этапа И21: строка\n"
        "`checks: 33, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
        "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:2980`);",
    ),
    (
        "docs/03_implementation/HARNESS_INTEGRATION.md",
        "фасад — 54 операции, CLI — 21 подкоманда; чекер — 32 проверки.",
        "фасад — 54 операции, CLI — 21 подкоманда; чекер — 33 проверки.",
    ),
    (
        "docs/03_implementation/EDITIONS-PRO.md",
        "Чекер — **32 проверки**:",
        "Чекер — **33 проверки**:",
    ),
    (
        "docs/skills/ragraf-core/reference/repair.md",
        "**0 ошибок, 0 предупреждений, 32 проверки**",
        "**0 ошибок, 0 предупреждений, 33 проверки**",
    ),
    (
        "harness/skills/ragraf-core/reference/repair.md",
        "**0 ошибок, 0 предупреждений, 32 проверки**",
        "**0 ошибок, 0 предупреждений, 33 проверки**",
    ),
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)

    by_file: dict[str, list[tuple[str, str]]] = {}
    for name, old, new in REPLACEMENTS:
        by_file.setdefault(name, []).append((old, new))

    problems = 0
    for name, pairs in by_file.items():
        path = root / name
        if not path.is_file():
            print(f"ОТКАЗ: нет {name}")
            problems += 1
            continue
        text = path.read_text(encoding="utf-8")
        original = text
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОТКАЗ: {name}: место найдено {count} раз вместо одного: {old.splitlines()[0][:70]!r}")
                problems += 1
                continue
            text = text.replace(old, new, 1)
            print(f"правка: {name} — заменено 1 место")
        if text != original and not args.dry:
            path.write_bytes(text.encode("utf-8"))
        if "32 проверк" in text:
            print(f"ВНИМАНИЕ: в {name} осталось упоминание «32 проверк» — проверить вручную")
    print(f"отклонений: {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
