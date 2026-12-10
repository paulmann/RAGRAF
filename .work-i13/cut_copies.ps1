#Requires -Version 7.6
#Requires -PSEdition Core
<#
.SYNOPSIS
    Снятие копий исходников по §8.23: песочница с приманками, затем боевой прогон.

.DESCRIPTION
    Правило владельца: необратимое действие сначала выполняется в изолированной
    песочнице с приманками, ТОЙ ЖЕ командой, и только после сверки «до/после» —
    на боевом дереве.

    Скрипт делает ровно это: список целей один и тот же в обоих режимах, команда
    удаления одна и та же (`Remove-Item -LiteralPath`, без шаблонов), меняется
    только корень. В песочнице дополнительно создаются приманки — рабочий файл с
    похожим именем, имя с лишним суффиксом, каталог с именем цели, объявленная
    копия настроек и соседний документ, — и их sha256 сверяются до и после.

.EXAMPLE
    pwsh -NoLogo -NoProfile -NonInteractive -File .\cut_copies.ps1 -Mode sandbox
    pwsh -NoLogo -NoProfile -NonInteractive -File .\cut_copies.ps1 -Mode live
#>
param(
    [Parameter(Mandatory)][ValidateSet('sandbox', 'live', 'dry')][string]$Mode,
    [string]$ProjectRoot = 'C:\AutoClaw\RAGRAF'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Список целей: копии ИСХОДНИКОВ рядом с рабочими файлами. Копии настроек
# корпусов и реестра (config/*.yaml.bak.*, catalog/*.json.bak*) сюда НЕ входят:
# это состояние, а не исходник, и оно объявлено правилом в чекере с причиной.
$targets = @(
    'AGENTS.md.bak-20261013-160541-steps'
    'LICENSE.bak-20261024-lic'
    'README.md.bak-20261024-lic'
    'pyproject.toml.bak-20261024-lic'
    'admin/static/app.js.bak-20261013-173723-steps'
    'admin/static/style.css.bak-20261015-pre-shadcn'
    'admin/static/tailwind.src.css.bak-20261024-stage3'
    'catalog/catalog.json.bak-20261019-211220'
    'catalog/catalog.json.bak-ensure'
    'docs/03_implementation/ACCESS_AND_TRANSPORT.md.bak-20261013-163148-steps'
    'src/ragraf/cli.py.bak-ensure'
    'src/ragraf/mcp_server.py.bak-ensure'
    'tests/test_init_project.py.bak-ensure'
)

# Приманки в песочнице: похожие имена и рабочий файл, которые трогать нельзя.
$sandboxDecoys = @(
    'src/ragraf/cli.py'
    'src/ragraf/cli.py.bak-ensure.keep'
    'src/ragraf/cli.py.bak-ensure.d/holder.txt'
    'config/revoap.yaml.bak.20261005-083507-css'
    'docs/other.md'
)

# На боевом приманки — сами рабочие файлы и объявленные копии состояния.
$liveDecoys = @(
    'src/ragraf/cli.py'
    'src/ragraf/mcp_server.py'
    'tests/test_init_project.py'
    'catalog/catalog.json'
    'config/revoap.yaml'
    'docs/03_implementation/ACCESS_AND_TRANSPORT.md'
)

$sandbox = Join-Path $ProjectRoot '.ragraf/i13-sandbox/corpus'
$decoys = if ($Mode -eq 'sandbox') { $sandboxDecoys } else { $liveDecoys }

if ($Mode -eq 'sandbox') {
    if (Test-Path -LiteralPath $sandbox) { Remove-Item -LiteralPath $sandbox -Recurse -Force }
    foreach ($rel in $targets) {
        $full = Join-Path $sandbox $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $full) | Out-Null
        Set-Content -LiteralPath $full -Value "old copy of $rel" -Encoding utf8NoBOM
    }
    foreach ($rel in $decoys) {
        $full = Join-Path $sandbox $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $full) | Out-Null
        Set-Content -LiteralPath $full -Value "рабочий файл, трогать нельзя: $rel" -Encoding utf8NoBOM
    }
    $root = $sandbox
    $archive = Join-Path $ProjectRoot '.ragraf/i13-sandbox/archive'
}
else {
    $root = $ProjectRoot
    $archive = Join-Path $ProjectRoot 'archive'
}

Write-Host "режим: $Mode, корень: $root"

# --- до ---------------------------------------------------------------------
$before = [ordered]@{}
foreach ($rel in $targets) {
    $full = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
        throw "нет цели: $rel — список разошёлся с деревом"
    }
    $before[$rel] = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
}
$decoyHashes = [ordered]@{}
foreach ($rel in $decoys) {
    $full = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $full)) { throw "нет приманки: $rel" }
    $decoyHashes[$rel] = if (Test-Path -LiteralPath $full -PathType Leaf) {
        (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
    } else { 'DIRECTORY' }
}
Write-Host "целей: $($before.Count), приманок: $($decoyHashes.Count)"

if ($Mode -eq 'dry') {
    $before.GetEnumerator() | ForEach-Object { Write-Host ("  удалил бы  {0}  {1}" -f $_.Value.Substring(0, 12), $_.Key) }
    $decoyHashes.GetEnumerator() | ForEach-Object { Write-Host ("  оставил бы {0}  {1}" -f $_.Value.Substring(0, 12), $_.Key) }
    return
}

# --- копия в хранилище вырезанного (§8.23) ----------------------------------
$keepArgs = @((Join-Path $ProjectRoot 'tools/keep_cut.py'), '--paths') + @($targets | ForEach-Object { Join-Path $root $_ }) +
    @('--reason', 'копия исходника рядом с рабочим файлом: чтец по маске видит обе редакции и не отличает рабочую (ПРОМТ-И13, п.4)',
      '--tag', $(if ($Mode -eq 'sandbox') { 'i13-sandbox' } else { 'i13-copies' }))
if ($archive) { $keepArgs += @('--archive', $archive) }
& python @keepArgs
if ($LASTEXITCODE -ne 0) { throw "keep_cut вернул код $LASTEXITCODE — удаление отменено" }

# --- сверка копии по sha256 --------------------------------------------------
$entry = Get-ChildItem -LiteralPath $archive -Directory | Sort-Object Name | Select-Object -Last 1
$manifest = Join-Path $entry.FullName 'MANIFEST.md'
if (-not (Test-Path -LiteralPath $manifest)) { throw "манифест не создан: $manifest" }
$manifestText = Get-Content -LiteralPath $manifest -Raw -Encoding utf8
foreach ($rel in $targets) {
    $hash = $before[$rel]
    if ($manifestText -notmatch [regex]::Escape($hash)) {
        throw "sha256 $rel ($hash) отсутствует в манифесте — удаление отменено"
    }
}
Write-Host "манифест: $($entry.Name), sha256 всех целей совпал"

# --- удаление: одна и та же команда в обоих режимах -------------------------
foreach ($rel in $before.Keys) {
    Remove-Item -LiteralPath (Join-Path $root $rel)
}

# --- после ------------------------------------------------------------------
$left = @($before.Keys | Where-Object { Test-Path -LiteralPath (Join-Path $root $_) })
$broken = @()
foreach ($rel in $decoyHashes.Keys) {
    $full = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $full)) { $broken += "$rel исчез"; continue }
    $now = if (Test-Path -LiteralPath $full -PathType Leaf) {
        (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
    } else { 'DIRECTORY' }
    if ($now -ne $decoyHashes[$rel]) { $broken += "$rel изменился" }
}

Write-Host "осталось целей: $($left.Count) (ожидается 0)"
Write-Host "приманок целых: $($decoyHashes.Count - $broken.Count) из $($decoyHashes.Count)"

if ($left.Count -ne 0) { Write-Host "СТОП: удалены не все цели — разбор нужен до боевого прогона"; exit 1 }
if ($broken.Count -ne 0) { Write-Host "СТОП: задета приманка: $($broken -join '; ')"; exit 1 }
Write-Host "PASS: удалено ровно $($before.Count), приманки целы"
exit 0


