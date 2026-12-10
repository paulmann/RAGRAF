#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка чекера конвенций и документов для этапа И28: 36-я проверка Test-ProseProfile.

Каждая замена ищется как точный фрагмент; если фрагмент не найден или найден
больше одного раза — скрипт падает, ничего не записав (правка «на глазок» по
анкору запрещена: молча пропущенная замена хуже ошибки).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

FUNCTION = '''function Test-ProseProfile {
    <#
    .SYNOPSIS
        Проза переводов README считается: раздел за разделом, абзац за абзацем.

    .DESCRIPTION
        Измеренный дефект (27.10.2026, этап И28). К этому моменту перевод
        подтверждался структурой разделов, ссылками, числами индекса и
        терминологией — и каждая из этих проверок честно называла границу: смысл
        фраз машинной проверке не поддаётся. Но между смыслом и словом есть слой,
        который поддаётся счёту, и его не сторожил никто. Профиль раздела в
        `tools/check_translations.py` (`section_profile`) состоит из двух чисел —
        блоков команд и строк таблиц; прозы в нём нет. Поэтому перевод, из
        которого пропал абзац, оставался «полным»: структура совпала, ссылки на
        месте, числа сошлись, а текста меньше. Пропавшее предложение внутри
        абзаца не видел вообще никто: ни число разделов, ни профиль, ни ссылки,
        ни словарь терминов на такое не реагируют.

        Свойства проверяет `tools/check_prose_profile.py`: в каждом разделе
        считается число абзацев прозы, в каждом абзаце — число предложений, и
        расхождение с `README.md` сверх допуска это находка с номером раздела,
        номером абзаца и обоими числами. Допуски объявлены ДАННЫМИ
        (`docs/03_implementation/prose.json`) и сняты замером: ноль по абзацам и
        ноль по предложениям, потому что фактическое расхождение в пяти переводах
        равно нулю. Нулевой допуск — самый сильный: он ловит и пропавший абзац, и
        склейку двух абзацев в один, и потерянное предложение внутри абзаца.
        Границы счёта названы в шапке инструмента: проза в списках, таблицах,
        цитатах и блоках команд не считается, а знаки конца предложения
        разбираются по языку (латинские, `。！？`, `।`).

        Здесь к ним добавляется то, что видно только PowerShell: языки из
        объявления допусков сверяются с тем, что инструмент действительно
        осмотрел, и с файлами в `community/`. Иначе новый перевод `README.fr.md`
        появился бы в дереве, не попал ни в объявление, ни в осмотр — и прогон
        остался бы зелёным ровно на том классе дефекта, ради которого этот чекер
        написан.

        Молчаливый пропуск запрещён: нет скрипта, нет python или ноль осмотренных
        объектов — это провал, а не «нечего проверять».
    #>
    $problems = [System.Collections.Generic.List[string]]::new()
    $checkName = 'translation prose matches the main document'

    $toolPath = Join-Path $script:ProjectRoot 'tools/check_prose_profile.py'
    if (-not (Test-Path -LiteralPath $toolPath)) {
        return New-CheckResult -Name $checkName -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: нет tools/check_prose_profile.py')
    }

    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) {
        return New-CheckResult -Name $checkName -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: python не найден в PATH')
    }

    $output = & $python.Source $toolPath --root $script:ProjectRoot 2>&1
    $code = $LASTEXITCODE
    $text = ($output | Out-String).Trim()
    Write-Host "    проза переводов: $text"

    $lines = @($output | Where-Object { $_ -is [string] })
    $examinedText = ([regex]::Match($text, 'осмотрено:\\s*(\\d+)')).Groups[1].Value
    $examined = if ($examinedText) { [int]$examinedText } else { 0 }

    if ($code -ne 0) {
        foreach ($line in $lines) {
            if ($line -match '^\\s*FAIL:') { $problems.Add(($line -replace '^\\s*FAIL:\\s*', '')) }
        }
        if ($problems.Count -eq 0) {
            $problems.Add("проверка прозы переводов завершилась кодом $code без расшифровки")
        }
    }

    # Языки из объявления допусков сверяются с осмотренными. Инструмент печатает
    # строку «язык: <код> — разделов N, абзацев M» на каждый перевод, который
    # действительно прочитал; язык, о котором отчёта нет, остался непроверенным.
    $prosePath = Join-Path $script:ProjectRoot 'docs/03_implementation/prose.json'
    $declared = @()
    if (Test-Path -LiteralPath $prosePath) {
        $examined++
        try {
            $prose = (Get-ProjectText $prosePath) | ConvertFrom-Json
            $declared = @($prose.languages.PSObject.Properties.Name)
        }
        catch {
            $problems.Add('docs/03_implementation/prose.json не разобран: допуски объявлены, а осмотреть их нечем')
            $declared = @()
        }
    }
    else {
        $problems.Add('нет docs/03_implementation/prose.json: допуски проверки прозы не объявлены данными')
    }

    $seen = @($lines | Where-Object { $_ -match '^язык:\\s+\\S' } |
        ForEach-Object { (($_ -replace '^язык:\\s+', '') -replace '\\s+—.*$', '').Trim() })

    if ($declared.Count -eq 0 -and $problems.Count -eq 0) {
        $problems.Add('в объявлении нет ни одного языка: допуски пусты, а проверка объявлена')
    }
    foreach ($language in $declared) {
        $examined++
        if ($seen -notcontains $language) {
            $problems.Add("язык '$language' объявлен в допусках, но проверка его не осмотрела: строки «язык: $language» в выводе нет")
        }
    }

    # Файлы в community/ сверяются с осмотренным: новый перевод не должен
    # оставаться непроверенным даже там, где о нём молчит объявление.
    $community = Join-Path $script:ProjectRoot 'community'
    $translations = @(if (Test-Path -LiteralPath $community) {
        Get-ChildItem -LiteralPath $community -File -Filter 'README.*.md' -ErrorAction SilentlyContinue
    })
    $examined++
    if ($translations.Count -eq 0) {
        $problems.Add('в community/ нет ни одного перевода README.*.md: прозу объявлено проверять, а сверять не с чем')
    }
    if ($translations.Count -gt 0 -and $seen.Count -ne $translations.Count) {
        $problems.Add("инструмент осмотрел $($seen.Count) переводов, а в community/ их $($translations.Count): перечень и осмотр разошлись")
    }

    if ($examined -eq 0) {
        return New-CheckResult -Name $checkName -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: ни одного объекта не осмотрено — это ложный PASS')
    }

    return New-CheckResult -Name $checkName -Ok ($problems.Count -eq 0) -Examined $examined -Details $problems
}

'''

HEADER_PARAGRAPH = '''    фразы, — зелёный результат не означает «перевод верен».

    27.10.2026 добавлена проверка прозы переводов (Test-ProseProfile): в каждом
    разделе считается число абзацев прозы, в каждом абзаце — число предложений, и
    расхождение с README.md сверх объявленного допуска это находка. Допуски лежат
    ДАННЫМИ (docs/03_implementation/prose.json) и сняты замером — ноль по абзацам
    и ноль по предложениям. Граница названа и здесь: проверяется счёт, а не смысл
    предложения; проза в списках, таблицах и блоках команд не считается.
'''

AGENTS_NEW = '''`checks: 36` (замер 27 октября 2026, добавлена проверка `Test-ProseProfile`:
проза переводов — число абзацев в разделе и предложений в абзаце; перед ней тем же
днём `Test-Glossary` — терминология переводов; строка
`checks: 36, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число
проверок — это `$script:CheckFunctions.Count`
(`tools/Invoke-ProjectDoctrine.ps1:3172`): читать его из строки результата, а не
из текста ниже.
'''

CONTEXT_NEW_SUMMARY = '''Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**36 проверок**,
строка `checks:` в выводе; замер 27 октября 2026 после этапа И28:
`checks: 36, errors: 0, warnings: 0, Result: PASS`). Новые проверки —'''

CONTEXT_NEW_BASELINE = '''`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 36`
(замер 27 октября 2026, добавлена `Test-ProseProfile` — проза переводов считается
раздел за разделом; перед ней тем же днём `Test-Glossary` — терминология переводов объявлена данными, а ещё раньше `Test-RagrafIgnored` — `.ragraf` не попадает в git: строка
`checks: 36, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть
столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3172`);
читать его из этой строки, а не из текста ниже.
'''

CONTEXT_HISTORY = '''---

**27 октября 2026, этап И28: проза переводов.** Тридцать шестая проверка
(`Test-ProseProfile`) закрывает следующий слой после терминологии: `check_translations`
подтверждал структуру раздела (блоки команд, строки таблиц), `check_glossary` —
слово термина, а прозу не считал никто. Перевод, из которого пропал абзац, проходил
зелёным: структура та же, ссылки на месте, числа сошлись. Пропавшее предложение
внутри абзаца не видел вообще ни один замер.

Что сделано: счёт прозы вынесен в `tools/check_prose_profile.py` — разделы `##`,
внутри абзацы прозы (строки разметки и продолжения списков не считаются), внутри
абзаца границы предложений по знакам языка (латинские `. ! ? …`, китайские `。！？`,
деванади `।`), сокращения не считаются концом. Допуски объявлены ДАННЫМИ
(`docs/03_implementation/prose.json`, по языку: абзацев в разделе и предложений в
абзаце) и сняты замером, а не назначены: первый замер черновым счётчиком дал
расхождения во всех пяти переводах, и все они оказались дефектами счёта, а не
пропущенной прозой. Дефекты счёта, найденные замером: строки-продолжения списков
считались абзацами; `。` без пробела после себя не признавалась концом предложения;
`.` после жирного шрифта (`**On the model cache.**`) не признавалась концом
предложения; сокращение `в.` съедало конец слова (`проектов.`). После их устранения
расхождение равно нулю, поэтому объявленный допуск — 0 и по абзацам, и по
предложениям.

Граница названа в шапке инструмента и в отчёте о выпуске: смысл предложений
по-прежнему не проверяется, проза в списках, таблицах, цитатах и блоках команд не
считается, а законное для языка различие (одно английское предложение передано
двумя) при нулевом допуске станет находкой — расширение допуска это решение
владельца, названное числом в данных.

'''

EDITS = [
    # 1. Шапка чекера: номер проверок.
    ("tools/Invoke-ProjectDoctrine.ps1",
     "    35 проверок — ровно столько",
     "    36 проверок — ровно столько"),
    # 2. Шапка чекера: абзац про новую проверку.
    ("tools/Invoke-ProjectDoctrine.ps1",
     "    фразы, — зелёный результат не означает «перевод верен».\n",
     HEADER_PARAGRAPH),
    # 3. Реестр: 36-я запись.
    ("tools/Invoke-ProjectDoctrine.ps1",
     "    'Test-Glossary'\n)",
     "    'Test-Glossary'\n    'Test-ProseProfile'\n)"),
    # 4. Функция перед реестром.
    ("tools/Invoke-ProjectDoctrine.ps1",
     "$script:CheckFunctions = @(\n",
     FUNCTION + "$script:CheckFunctions = @(\n"),
    # 5. AGENTS.md: baseline.
    ("AGENTS.md",
     "`checks: 35` (замер 27 октября 2026, добавлена проверка `Test-Glossary`:\n"
     "терминология переводов; строка\n"
     "`checks: 35, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число\n"
     "проверок — это `$script:CheckFunctions.Count`\n"
     "(`tools/Invoke-ProjectDoctrine.ps1:3172`): читать его из строки результата, а не\n"
     "из текста ниже.\n",
     AGENTS_NEW),
    # 6. AGENTS-context.md: сводка по инструментам.
    ("docs/AGENTS-context.md",
     "Единый чекер конвенций — `tools/Invoke-ProjectDoctrine.ps1` (**35 проверок**,\n"
     "строка `checks:` в выводе; замер 27 октября 2026 после этапа И27:\n"
     "`checks: 35, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
     CONTEXT_NEW_SUMMARY),
    # 7. AGENTS-context.md: baseline.
    ("docs/AGENTS-context.md",
     "`tools/Invoke-ProjectDoctrine.ps1` даёт: **0 ошибок, 0 предупреждений**, `checks: 35`\n"
     "(замер 27 октября 2026, добавлена `Test-Glossary` — терминология переводов объявлена данными; перед ней тем же днём `Test-RagrafIgnored` — `.ragraf` не попадает в git: строка\n"
     "`checks: 35, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число проверок — это `$script:CheckFunctions.Count`, то есть\n"
     "столько, сколько правил реально подключено (`tools/Invoke-ProjectDoctrine.ps1:3172`);\n"
     "читать его из этой строки, а не из текста ниже.\n",
     CONTEXT_NEW_BASELINE),
    # 8. AGENTS-context.md: история проверок.
    ("docs/AGENTS-context.md",
     "пропущенное при сохранённой структуре раздела предложение не видно и здесь.\n\n---\n",
     "пропущенное при сохранённой структуре раздела предложение не видно и здесь.\n\n"
     + CONTEXT_HISTORY),
]


def main() -> int:
    payload: dict[Path, str] = {}
    for relative, old, new in EDITS:
        path = ROOT / relative
        text = payload.get(path) or path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"ОСТАНОВ: в {relative} фрагмент найден {count} раз(а), ожидалось 1:\n{old[:160]!r}")
            return 1
        payload[path] = text.replace(old, new)

    for path, text in payload.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"записан: {path.relative_to(ROOT)} — {len(text)} символов")
    return 0


if __name__ == "__main__":
    sys.exit(main())
