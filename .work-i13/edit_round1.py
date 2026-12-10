"""Правки ПРОМТ-И13: снимок индекса, числа интеграции, проверка адресов в чекере."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

# --- README: снимок индекса привязан к ревизии -----------------------------
README = [
    (
        "собственный индекс RAGRAF — 804 файла, 4 771 узел и 61 080 рёбер "
        "(точные числа и действующая ревизия — `python tools/ragraf.py -p config/ragraf.yaml status`).",
        "собственный индекс RAGRAF на ревизии rev-0284 — 810 файлов, 4 814 узла и "
        "62 162 ребра (снимок сверяется с записью ревизии проверкой `Test-DocumentedNumbers`; "
        "действующие числа — `python tools/ragraf.py -p config/ragraf.yaml status`).",
    ),
]

# --- Три документа интеграции: числа к факту -------------------------------
HARNESS = [
    (
        "## 2a. Состояние после G0–G7 (19.10.2026)",
        "## 2a. Состояние на 25.10.2026 (ревизия rev-0284)",
    ),
    (
        "`search` + `live_read`) и локальная польза (CLI `feedback`, `analytics`,\n"
        "страница `/value`). Сервер отдаёт **41 инструмент**, фасад — 39 операций,\n"
        "CLI — 19 подкоманд; чекер — 22 проверки.",
        "`search` + `live_read`) и локальная польза (CLI `feedback`, `analytics`,\n"
        "страница `/value`). Числа берутся из кода, а не из этого текста, и сверяются\n"
        "проверкой `Test-DocumentedNumbers`: сервер отдаёт **59 инструментов**,\n"
        "фасад — 49 операций, CLI — 21 подкоманда; чекер — 30 проверок.",
    ),
]

AUTOCLAW = [
    (
        "## 6a. Состояние после G0–G7 (19.10.2026)",
        "## 6a. Состояние на 25.10.2026 (ревизия rev-0284)",
    ),
    (
        "(`feedback`, `analytics`, страница `/value`). Сервер отдаёт **41 инструмент**,\n"
        "фасад — 39 операций, CLI — 19 подкоманд.",
        "(`feedback`, `analytics`, страница `/value`). Числа сверяются с кодом\n"
        "(`Test-DocumentedNumbers`): сервер отдаёт **59 инструментов**, фасад —\n"
        "49 операций, CLI — 21 подкоманда.",
    ),
]

AGENTS_SETUP = [
    (
        "в DeepSeek Harness и AutoClaw**. Числа проверены по коду: 41 инструмент MCP,\n"
        "39 операций фасада, 19 подкоманд CLI, 16 языков разбора деревом и 11 текстовых\n"
        "языков (включая `document`).",
        "в DeepSeek Harness и AutoClaw**. Числа сверяются с кодом проверкой\n"
        "`Test-DocumentedNumbers`: 59 инструментов MCP, 49 операций фасада, 21 подкоманда\n"
        "CLI, 29 языков разбора деревом и 40 текстовых (включая `document`).",
    ),
    (
        "Дата: 19.10.2026. Проект: `RAGRAF`.",
        "Дата: 19.10.2026, числа обновлены 25.10.2026. Проект: `RAGRAF`.",
    ),
]

SIMPLE_FILES = {
    "README.md": README,
    "docs/03_implementation/HARNESS_INTEGRATION.md": HARNESS,
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md": AUTOCLAW,
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md": AGENTS_SETUP,
}

# --- Чекер ----------------------------------------------------------------
NEW_CHECK = r'''
function Test-DocumentAddresses {
    <#
    .SYNOPSIS
        Ссылки «файл:строка» в документах текущего состояния ведут туда, куда говорят.

    .DESCRIPTION
        Измеренный дефект (25.10.2026, ПРОМТ-И13): из 40 объявленных ссылок 31 вела
        не в тот объект. `tools/Invoke-ProjectDoctrine.ps1:2386` указывала в пустую
        строку (свойства двинули код), `src/ragraf/cli.py:336-356` — в запись прогона
        вместо отказа `slice`, `store.py:122-131` — в загрузку sqlite-vec вместо DDL
        таблицы `node`. Файл существовал, номер был в пределах файла, разошёлся
        ОБЪЕКТ — поэтому глазами это не видно, а «документ указывает в пустоту»
        стоит доверия к факту.

        Разбор не повторяется здесь: за него отвечает `tools/check_line_refs.py`, а
        чекер берёт наблюдения из его машинного ответа. Две реализации одного
        правила расходятся — в этом проекте так уже было.
    #>
    $problems = [System.Collections.Generic.List[string]]::new()

    $toolPath = Join-Path $script:ProjectRoot 'tools/check_line_refs.py'
    if (-not (Test-Path -LiteralPath $toolPath)) {
        return New-CheckResult -Name 'document addresses point at their object' -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: нет tools/check_line_refs.py — адреса документов не проверяются')
    }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) {
        return New-CheckResult -Name 'document addresses point at their object' -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: python не найден в PATH')
    }

    $raw = & $python.Source $toolPath --json 2>&1
    $code = $LASTEXITCODE
    $payload = $null
    try { $payload = ($raw | Out-String) | ConvertFrom-Json } catch { $payload = $null }
    if (-not $payload) {
        return New-CheckResult -Name 'document addresses point at their object' -Ok $false -Examined 0 `
            -Details @("машинный ответ проверки адресов не разобран (код $code): " + (($raw | Out-String).Trim()))
    }

    $examined = [int]$payload.refs + [int]$payload.pairs
    Write-Host ("    адреса документов: ссылок {0}, пар {1}, находок {2}, код {3}" -f `
        $payload.refs, $payload.pairs, @($payload.failures).Count, $code)

    foreach ($item in @($payload.failures)) {
        $problems.Add("$($item.doc):$($item.line) — $($item.ref) [$($item.kind)] $($item.detail)")
    }
    if ($code -eq 2 -or $examined -eq 0) {
        $problems.Add('ни одной ссылки не осмотрено: «ноль проверенных адресов» — это не PASS')
    }

    return New-CheckResult -Name 'document addresses point at their object' -Ok ($problems.Count -eq 0) -Examined $examined -Details $problems
}
'''

CHECKER = [
    # шапка: число проверок — против реестра
    ("    29 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;",
     "    30 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"),
    # реестр: новая проверка в КОНЦЕ, чтобы номера прежних не сдвинулись
    ("    'Test-OfflineAttestation'\n)",
     "    'Test-OfflineAttestation'\n    'Test-DocumentAddresses'\n)"),
    # сама проверка
    ("$script:CheckFunctions = @(", None),  # заполняется ниже: вставка перед строкой
]

# Список документов и цикл сверки: расширяется тремя документами интеграции и
# получает средство «число берётся из кода».
OLD_DOCUMENTS = """    $documents = @(
        @{ Path = 'README.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*операци'; Label = 'операций фасада' },
        @{ Path = 'README.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*инструмент'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/03_implementation/INTEGRATION.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*инструмент'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/05_article/RAGRAF_ARTICLE.md'; Pattern = '(\\d+)\\s+операци'; Label = 'операций фасада' }
    )

    foreach ($doc in $documents) {
        $full = Join-Path $script:ProjectRoot $doc.Path
        if (-not (Test-Path -LiteralPath $full)) { continue }
        $examined++
        $text = Get-ProjectText $full
        $match = [regex]::Match($text, $doc.Pattern)
        if (-not $match.Success) { continue }

        $stated = [int]$match.Groups[1].Value
        $actual = $opCount
        if ($doc.Label -like 'инструментов*') { $actual = $toolCount }

        if ($stated -ne $actual) {
            $problems.Add("$($doc.Path) называет $stated $($doc.Label), в коде их $actual")
        }
    }
"""

NEW_DOCUMENTS = """    # Документы, которые называют числа поверхности продукта. Три документа
    # интеграции добавлены 25.10.2026 (ПРОМТ-И13): они отстали на 10 операций,
    # 18 инструментов, 2 подкоманды, 7 проверок и 13 языков дерева, при этом
    # читаются как действующее описание. `Kind` — из какого числа брать факт.
    $documents = @(
        @{ Path = 'README.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*операци'; Kind = 'ops'; Label = 'операций фасада' },
        @{ Path = 'README.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*инструмент'; Kind = 'tools'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/03_implementation/INTEGRATION.md'; Pattern = '\\*\\*(\\d+)\\s*(?:\\*\\*)?\\s*инструмент'; Kind = 'tools'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/05_article/RAGRAF_ARTICLE.md'; Pattern = '(\\d+)\\s+операци'; Kind = 'ops'; Label = 'операций фасада' },
        @{ Path = 'docs/03_implementation/HARNESS_INTEGRATION.md'; Pattern = 'сервер отдаёт \\*\\*(\\d+) инструмент'; Kind = 'tools'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/03_implementation/HARNESS_INTEGRATION.md'; Pattern = 'фасад — (\\d+) операци'; Kind = 'ops'; Label = 'операций фасада' },
        @{ Path = 'docs/03_implementation/HARNESS_INTEGRATION.md'; Pattern = 'CLI — (\\d+) подкоманд'; Kind = 'subcommands'; Label = 'подкоманд CLI' },
        @{ Path = 'docs/03_implementation/HARNESS_INTEGRATION.md'; Pattern = 'чекер — (\\d+) провер'; Kind = 'checks'; Label = 'проверок чекера' },
        @{ Path = 'docs/03_implementation/AUTOCLAW_INTEGRATION.md'; Pattern = 'Сервер отдаёт \\*\\*(\\d+) инструмент'; Kind = 'tools'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/03_implementation/AUTOCLAW_INTEGRATION.md'; Pattern = 'фасад —\\s+(\\d+) операци'; Kind = 'ops'; Label = 'операций фасада' },
        @{ Path = 'docs/03_implementation/AUTOCLAW_INTEGRATION.md'; Pattern = 'CLI — (\\d+) подкоманд'; Kind = 'subcommands'; Label = 'подкоманд CLI' },
        @{ Path = 'docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md'; Pattern = '(\\d+) инструмент\\w* MCP'; Kind = 'tools'; Label = 'инструментов поверхности для агентов' },
        @{ Path = 'docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md'; Pattern = '(\\d+) операци\\w* фасада'; Kind = 'ops'; Label = 'операций фасада' },
        @{ Path = 'docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md'; Pattern = '(\\d+) подкоманд\\w* CLI'; Kind = 'subcommands'; Label = 'подкоманд CLI' },
        @{ Path = 'docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md'; Pattern = '(\\d+) язык\\w* разбора деревом'; Kind = 'tree'; Label = 'языков разбора деревом' },
        @{ Path = 'docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md'; Pattern = '(\\d+) текстов\\w*'; Kind = 'text'; Label = 'текстовых языков' }
    )
"""

NEW_LOOP = """    # Число подкоманд нужно до сверки документов: цикл ниже идёт последним,
    # чтобы факты всех шести чисел были уже посчитаны.
    $docSubcommands = $subcommandCount
    $treeLangs = 0
    $textLangs = 0
    $factsTool = Join-Path $script:ProjectRoot 'tools/count_surface.py'
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not (Test-Path -LiteralPath $factsTool)) {
        $problems.Add('нет tools/count_surface.py: число языков разбора и текстовых не сверить с кодом')
    }
    elseif (-not $python) {
        $problems.Add('python не найден в PATH: число языков разбора и текстовых не сверить с кодом')
    }
    else {
        $examined++
        $rawFacts = & $python.Source $factsTool 2>&1
        $facts = $null
        try { $facts = ($rawFacts | Out-String) | ConvertFrom-Json } catch { $facts = $null }
        if (-not $facts -or -not $facts.PSObject.Properties['tree_langs']) {
            $problems.Add('числа поверхности по tools/count_surface.py не разобраны: ' + (($rawFacts | Out-String).Trim()))
        }
        else {
            $treeLangs = [int]$facts.tree_langs
            $textLangs = [int]$facts.text_langs
        }
    }

    foreach ($doc in $documents) {
        $full = Join-Path $script:ProjectRoot $doc.Path
        if (-not (Test-Path -LiteralPath $full)) {
            $problems.Add("документ $($doc.Path) из списка отсутствует: заявление о $($doc.Label) проверить нечем")
            continue
        }
        $examined++
        $text = Get-ProjectText $full
        $match = [regex]::Match($text, $doc.Pattern)
        if (-not $match.Success) {
            # Молчаливый `continue` на этом месте и был дефектом: документ,
            # переставший называть число, выглядел проверенным.
            $problems.Add("$($doc.Path) не называет $($doc.Label): заявление проверить нечем")
            continue
        }

        $stated = [int]$match.Groups[1].Value
        $actual = switch ($doc.Kind) {
            'ops' { $opCount }
            'tools' { $toolCount }
            'subcommands' { $docSubcommands }
            'checks' { @($script:CheckFunctions).Count }
            'tree' { $treeLangs }
            'text' { $textLangs }
            default { -1 }
        }

        if ($stated -ne $actual) {
            $problems.Add("$($doc.Path) называет $stated $($doc.Label), в коде их $actual")
        }
    }
"""

NEW_SNAPSHOT = """    # Снимок индекса в README — против ЗАПИСИ РЕВИЗИИ, а не против литерала.
    # Измеренный дефект (25.10.2026): README называл 804 файла, 4 771 узел и
    # 61 080 рёбер при фактических 810 / 4 814 / 62 162, а пометка «сверены
    # 25.10.2026» выдавала это за измерение текущего состояния. Теперь документ
    # обязан назвать ревизию, а числа сверяются с её записью в базе графа.
    $readmeForSnapshot = Join-Path $script:ProjectRoot 'README.md'
    if (Test-Path -LiteralPath $readmeForSnapshot) {
        $examined++
        $readmeText = (Get-ProjectText $readmeForSnapshot) -replace [char]0x00A0, ' '
        $snapshot = [regex]::Match($readmeText, 'на ревизии\\s+(rev-\\d+)\\s*—\\s*([\\d ]+?)\\s*файл\\w*,\\s*([\\d ]+?)\\s*узл\\w*\\s+и\\s+([\\d ]+?)\\s*ребр')
        if (-not $snapshot.Success) {
            $problems.Add('README не называет ревизию вместе с размерами индекса: снимок нельзя сверить с фактом, а значит он не измерение')
        }
        else {
            $snapshotTool = Join-Path $script:ProjectRoot 'tools/rev_snapshot.py'
            $python = Get-Command python -ErrorAction SilentlyContinue
            if (-not (Test-Path -LiteralPath $snapshotTool) -or -not $python) {
                $problems.Add('нет tools/rev_snapshot.py или python: размеры индекса в README сверить не с чем')
            }
            else {
                $rawSnapshot = & $python.Source $snapshotTool --rev $snapshot.Groups[1].Value 2>&1
                $revRow = $null
                try { $revRow = ($rawSnapshot | Out-String) | ConvertFrom-Json } catch { $revRow = $null }
                if (-not $revRow -or -not $revRow.PSObject.Properties['rev_id']) {
                    $problems.Add("снимок в README называет $($snapshot.Groups[1].Value), а записи такой ревизии нет: " + (($rawSnapshot | Out-String).Trim()))
                }
                else {
                    $statedFiles = [int](($snapshot.Groups[2].Value) -replace '\\s', '')
                    $statedNodes = [int](($snapshot.Groups[3].Value) -replace '\\s', '')
                    $statedEdges = [int](($snapshot.Groups[4].Value) -replace '\\s', '')
                    if ($statedFiles -ne [int]$revRow.files -or $statedNodes -ne [int]$revRow.nodes -or $statedEdges -ne [int]$revRow.edges) {
                        $problems.Add("README называет для $($revRow.rev_id) $statedFiles файлов, $statedNodes узлов и $statedEdges рёбер, а в записи ревизии $($revRow.files) / $($revRow.nodes) / $($revRow.edges)")
                    }
                }
            }
        }
    }
"""


def apply(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОТКАЗ {path.name}: фрагмент встречается {count} раз: {old[:70]!r}")
        text = text.replace(old, new)
    path.write_bytes(text.encode("utf-8"))


def main() -> int:
    checker_only = '--checker-only' in sys.argv
    if not checker_only:
        for name, pairs in SIMPLE_FILES.items():
            apply(ROOT / name, pairs)
            print(f"  {name}: {len(pairs)} правк(и)")

    checker = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
    text = checker.read_text(encoding="utf-8")

    # 1. шапка и реестр
    for old, new in CHECKER[:2]:
        if text.count(old) != 1:
            raise SystemExit(f"ОТКАЗ чекер: {old[:60]!r} встречается {text.count(old)} раз")
        text = text.replace(old, new)

    # 2. новая проверка — перед реестром
    anchor = "$script:CheckFunctions = @("
    if text.count(anchor) != 1:
        raise SystemExit("ОТКАЗ: якорь реестра не уникален")
    text = text.replace(anchor, NEW_CHECK.strip("\n") + "\n\n" + anchor)

    # 3. список документов: свойство вместо пересказа
    if text.count(OLD_DOCUMENTS) != 1:
        raise SystemExit("ОТКАЗ: блок $documents не совпал")
    text = text.replace(OLD_DOCUMENTS, NEW_DOCUMENTS)

    # 4. цикл сверки документов — в конец, где факты уже посчитаны
    anchor_budget = "    # Бюджет инструкций агента: заявление в AGENTS.md сравнивается с ФАКТИЧЕСКИМ"
    if text.count(anchor_budget) != 1:
        raise SystemExit("ОТКАЗ: якорь бюджета не уникален")
    text = text.replace(anchor_budget, NEW_SNAPSHOT + "\n" + NEW_LOOP + "\n" + anchor_budget)

    # 5. счётчик подкоманд — отдельной переменной (нужен позже по функции)
    old_sub = "        if ($subcommands.Count -lt 1) {"
    if text.count(old_sub) != 1:
        raise SystemExit("ОТКАЗ: блок подкоманд не найден")
    text = text.replace(
        old_sub,
        "        $subcommandCount = $subcommands.Count\n" + old_sub,
    )
    # инициализация до блока CLI: иначе StrictMode бросит при отсутствии cli.py
    old_init = ("    $cliPath = Join-Path $script:ProjectRoot 'src/ragraf/cli.py'\n"
                "    if (-not (Test-Path -LiteralPath $cliPath)) {\n"
                "        $problems.Add('нет src/ragraf/cli.py: число подкоманд CLI сверять не с чем')")
    if text.count(old_init) != 1:
        raise SystemExit("ОТКАЗ: инициализация счётчика подкоманд")
    text = text.replace(
        old_init,
        "    $subcommandCount = 0\n" + old_init,
    )

    checker.write_bytes(text.encode("utf-8"))
    print(f"  tools/Invoke-ProjectDoctrine.ps1: новая проверка + свойство снимка + три документа")
    return 0


if __name__ == "__main__":
    sys.exit(main())
