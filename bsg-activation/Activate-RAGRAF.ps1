#Requires -Version 7.6
#Requires -PSEdition Core
<#
.SYNOPSIS
    Активация издания RAGRAF Enterprise: лицензия, доверенный ключ, проверка.

.DESCRIPTION
    Обёртка над activate_ragraf.py: сама работа сделана на Python, потому что
    Python у установки RAGRAF есть всегда, а PowerShell 7.6 у пользователя может
    и не быть. Здесь только поиск интерпретатора Python и честная передача кода
    возврата: код 0 означает «издание enterprise действует».

    Ничего секретного файл не содержит: открытый ключ лицензии публичен, закрытый
    ключ подписи остаётся у правообладателя.

.PARAMETER Arguments
    Аргументы для activate_ragraf.py: --request, --bind, --status, --root, --help.

.EXAMPLE
    .\Activate-RAGRAF.ps1
    Активировать лицензией из этой же папки.

.EXAMPLE
    .\Activate-RAGRAF.ps1 --request
    Сделать заявку на эту установку для строгой привязки лицензии.
#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]] $Arguments = @()
)

$ErrorActionPreference = 'Stop'

$here = Split-Path -Parent $PSCommandPath
$worker = Join-Path $here 'activate_ragraf.py'
if (-not (Test-Path -LiteralPath $worker)) {
    throw "нет файла activate_ragraf.py рядом со скриптом: $here"
}

$python = $null
foreach ($candidate in @('python', 'python3')) {
    $found = Get-Command $candidate -ErrorAction SilentlyContinue
    if ($found) { $python = $found.Source; break }
}
if (-not $python) {
    Write-Host 'ОТКАЗ: Python 3 не найден в PATH: https://www.python.org/downloads/' -ForegroundColor Red
    exit 2
}

& $python $worker @Arguments
$code = $LASTEXITCODE
if ($code -eq 0) {
    Write-Host '[OK] активация завершена, издание действует.' -ForegroundColor Green
} else {
    Write-Host "[FAIL] активация не завершена, код $code. Причина напечатана выше." -ForegroundColor Red
}
exit $code
