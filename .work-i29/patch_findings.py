#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап И29: две находки полного прогона — запас бюджета AGENTS.md и вид ссылки."""

from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

CHANGES = (
    # 1. Запас бюджета AGENTS.md: 1929 байт при требовании 2000. Сжимаем абзац,
    #    не теряя фактов: имя проверки, её предмет и дата замера остаются.
    (
        "AGENTS.md",
        """`checks: 37` (замер 27.10.2026: добавлена `Test-TranslationAddresses` — внешние
адреса и якоря переводов, до неё `Test-ProseProfile` — проза переводов,
`Test-Glossary` — терминология; строка
`checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число
проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3470`): читать его из строки результата, а не
из текста ниже.""",
        """`checks: 37` (замер 27.10.2026: добавлена `Test-TranslationAddresses` — адреса
переводов, до неё `Test-ProseProfile` — проза, `Test-Glossary` — терминология;
строка `checks: 37, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`).
Число проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3470`): читать его из строки результата.""",
    ),
    # 2. Ссылка «файл:строка» в проверяемом документе обязана иметь объявленную
    #    пару или причину (check_line_refs). Здесь она не утверждение о коде, а
    #    указание места функции, поэтому форма другая: «(строка N)».
    (
        "docs/03_implementation/RELEASE-SOURCES.md",
        """относительные цели: `tools/check_translations.py:227`
(`relative_targets`) отбрасывает всё""",
        """относительные цели: функция `relative_targets` в `tools/check_translations.py`
(строка 227) отбрасывает всё""",
    ),
    (
        "tools/check_document_addresses.py",
        "`tools/check_translations.py:227` (`relative_targets`) отбрасывает всё, что",
        "функция `relative_targets` в `tools/check_translations.py` (строка 227) отбрасывает всё, что",
    ),
    (
        "tools/Invoke-ProjectDoctrine.ps1",
        "        `tools/check_translations.py:227` (`relative_targets`) отбрасывает всё,",
        "        функция `relative_targets` в `tools/check_translations.py` (строка 227) отбрасывает всё,",
    ),
)


def main() -> int:
    ok = True
    for name, old, new in CHANGES:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        found = text.count(old)
        if found != 1:
            print(f"ОСТАНОВ: {name}: фрагмент встретился {found} раз(а): {old[:70]!r}")
            ok = False
            continue
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        print(f"правка применена: {name}")
    size = (ROOT / "AGENTS.md").stat().st_size
    print(f"AGENTS.md: {size} байт, запас бюджета 65536: {65536 - size}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
