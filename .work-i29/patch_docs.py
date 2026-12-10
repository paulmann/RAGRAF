#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правки документов этапа И29: числа проверок и номера строк реестра."""

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHANGES = (
    # (файл, что заменить, на что, сколько раз ожидается)
    (
        "AGENTS.md",
        """`checks: 36` (замер 27.10.2026: добавлена `Test-ProseProfile` — проза переводов,
до неё `Test-Glossary` — терминология; строка
`checks: 36, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число
проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3307`): читать его из строки результата, а не
из текста ниже.""",
        """`checks: 37` (замер 27.10.2026: добавлена `Test-TranslationAddresses` — внешние
адреса и якоря переводов, до неё `Test-ProseProfile` — проза переводов,
`Test-Glossary` — терминология; строка
`checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число
проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3470`): читать его из строки результата, а не
из текста ниже.""",
        1,
    ),
    (
        "docs/AGENTS-context.md",
        """`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 36`
(замер 27 октября 2026, добавлена `Test-ProseProfile` — проза переводов считается
раздел за разделом; перед ней тем же днём `Test-Glossary` — терминология переводов объявлена данными, а ещё раньше `Test-RagrafIgnored` — `.ragraf` не попадает в git: строка
`checks: 36, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть
столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3307`);
читать его из этой строки, а не из текста ниже.""",
        """`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 37`
(замер 27 октября 2026, добавлена `Test-TranslationAddresses` — внешние адреса и
якоря переводов поимённо; перед ней тем же днём `Test-ProseProfile` — проза
переводов считается раздел за разделом, а до неё `Test-Glossary` — терминология
переводов объявлена данными и `Test-RagrafIgnored` — `.ragraf` не попадает в git:
строка
`checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть
столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3470`);
читать его из этой строки, а не из текста ниже.""",
        1,
    ),
    (
        "docs/AGENTS-context.md",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**36 проверок**,",
        "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**37 проверок**,",
        1,
    ),
    (
        "docs/AGENTS-context.md",
        "`checks: 36, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
        "`checks: 37, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
        1,
    ),
    (
        "docs/AGENTS-context.md",
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 36`",
        "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 37`",
        1,
    ),
    # Ссылка на построение relative_targets уточнена замером: строка 227, не 290.
    (
        "tools/check_document_addresses.py",
        "`tools/check_translations.py:290` (`relative_targets`) отбрасывает всё, что",
        "`tools/check_translations.py:227` (`relative_targets`) отбрасывает всё, что",
        1,
    ),
    (
        "tools/Invoke-ProjectDoctrine.ps1",
        "        `tools/check_translations.py:290` (`relative_targets`) отбрасывает всё,",
        "        `tools/check_translations.py:227` (`relative_targets`) отбрасывает всё,",
        1,
    ),
)


def main() -> int:
    failed = 0
    for name, old, new, expected in CHANGES:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        found = text.count(old)
        if found != expected:
            print(f"ОСТАНОВ: {name}: фрагмент встретился {found} раз(а), ожидалось {expected}: {old[:60]!r}")
            failed += 1
            continue
        path.write_text(text.replace(old, new, expected), encoding="utf-8", newline="\n")
        print(f"правка применена: {name} — {new.splitlines()[0][:70]!r}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
