"""31-я проверка: ни один файл поставки не скрыт от git.

Измеренный дефект (26.10.2026): `tests/fixtures/proj/config/app.local.php` ехал в
сборке, но `.gitignore` не пускал его в коммит — опубликованное дерево отличалось
от проверенного на файл, и это заметила только разведка публикации.

Проверка берёт наблюдения из `tools/check_delivery_visible_to_git.py` (одна
реализация правила, а не две) и добавляется В КОНЕЦ реестра, чтобы ординалы
прежних проверок не сдвинулись.
"""
from __future__ import annotations

import sys
from pathlib import Path

DOCTRINE = Path(r"C:\AutoClaw\RAGRAF\tools\Invoke-ProjectDoctrine.ps1")

FUNCTION = '''
function Test-DeliveryVisibleToGit {
    <#
    .SYNOPSIS
        Ни один файл поставки не скрыт от git правилом .gitignore.

    .DESCRIPTION
        Измеренный дефект (26.10.2026, публикация 0.3.1): файл
        `tests/fixtures/proj/config/app.local.php` входил в сборку поставки, но
        правило `config/` в `.gitignore` не пускало его в коммит. Сборщик переносил
        файл, проверяльщик его видел, а опубликованное дерево отличалось от
        проверенного на один файл. Свойство формулируется без имён файлов: состав
        поставки берётся из манифеста, а у git спрашивается про КАЖДЫЙ его файл.

        Разбор не повторяется здесь: за него отвечает
        `tools/check_delivery_visible_to_git.py`, а чекер берёт наблюдения из его
        машинного ответа. Две реализации одного правила расходятся — в этом проекте
        так уже было.

        Код 2 означает «не проверено» (git недоступен) и валит прогон: молчаливая
        зелень после провала проверки была бы вторым дефектом.
    #>
    $problems = [System.Collections.Generic.List[string]]::new()

    $toolPath = Join-Path $script:ProjectRoot 'tools/check_delivery_visible_to_git.py'
    if (-not (Test-Path -LiteralPath $toolPath)) {
        return New-CheckResult -Name 'delivery files are visible to git' -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: нет tools/check_delivery_visible_to_git.py — скрытые от git файлы поставки не проверяются')
    }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) {
        return New-CheckResult -Name 'delivery files are visible to git' -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: python не найден в PATH')
    }

    $raw = & $python.Source $toolPath --json 2>&1
    $code = $LASTEXITCODE
    $payload = $null
    try { $payload = ($raw | Out-String) | ConvertFrom-Json } catch { $payload = $null }
    if (-not $payload) {
        return New-CheckResult -Name 'delivery files are visible to git' -Ok $false -Examined 0 `
            -Details @("машинный ответ проверки не разобран (код $code): " + (($raw | Out-String).Trim()))
    }

    $examined = [int]$payload.delivered
    Write-Host ("    видимость поставки для git: файлов {0}, скрыто {1}, код {2}" -f `
        $payload.delivered, $payload.ignored, $code)

    foreach ($item in @($payload.failures)) {
        $problems.Add("$($item.path) — скрыт правилом $($item.rule): файл не попадёт в коммит")
    }
    if ($code -eq 2) {
        $problems.Add("не проверено: $($payload.error)")
    }
    if ($examined -eq 0) {
        $problems.Add('ни одного файла поставки не осмотрено: «ноль проверенных» — это не PASS')
    }

    return New-CheckResult -Name 'delivery files are visible to git' -Ok ($problems.Count -eq 0) -Examined $examined -Details $problems
}

'''

REGISTRY_OLD = """    'Test-DocumentAddresses'
)"""
REGISTRY_NEW = """    'Test-DocumentAddresses'
    'Test-DeliveryVisibleToGit'
)"""

HEADER_OLD = "    30 проверок — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"
HEADER_NEW = "    31 проверка — ровно столько, сколько записей в реестре `$script:CheckFunctions`;"


def main() -> int:
    text = DOCTRINE.read_text(encoding="utf-8")
    if "function Test-DeliveryVisibleToGit" in text:
        print("  проверка уже вставлена")
    else:
        anchor = "\n$script:CheckFunctions = @("
        if text.count(anchor) != 1:
            print(f"ОТКАЗ: якорь реестра встречается {text.count(anchor)} раз")
            return 1
        text = text.replace(anchor, FUNCTION + "\n$script:CheckFunctions = @(")
        print("  функция Test-DeliveryVisibleToGit вставлена перед реестром")
    for old, new in ((REGISTRY_OLD, REGISTRY_NEW), (HEADER_OLD, HEADER_NEW)):
        count = text.count(old)
        if count == 1:
            text = text.replace(old, new)
            print(f"  правка: {old.strip()[:40]}…")
        elif count == 0 and new in text:
            print("  уже применено")
        else:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old[:50]!r}")
            return 1
    DOCTRINE.write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
