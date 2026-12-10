"""Расширение Test-SourceMaterialHygiene: корни, объявленные нормы, приманки.

Измерено (ПРОМТ-И13, п.4): обход осматривал шесть корней, а 19 копий лежали в
`config`, `catalog`, `admin`, `docs` и в корне — вне осмотра. Три копии исходников
(`.bak-ensure`) были объявлены baseline и потому не снимались никогда.

Что сделано: корни расширены, baseline снят (файлы вырезаны по §8.23), вместо
него — объявленная норма с ПРИЧИНОЙ, узкая по двум признакам (каталог и имя).
Две обратные проверки не дают норме спрятать копию исходника: норма обязана
накрывать хотя бы один файл (иначе объявление устарело) и не вправе накрыть
файл вне своего каталога.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"

OLD_BASELINE = """    $baseline = @(
        'src/ragraf/cli.py.bak-ensure',
        'src/ragraf/mcp_server.py.bak-ensure',
        'tests/test_init_project.py.bak-ensure'
    )
"""

NEW_BASELINE = """    # Объявленные копии СОСТОЯНИЯ, а не исходника: причина названа, границы
    # узкие — каталог И образец имени. Прежний baseline перечислял три копии
    # исходников (`*.bak-ensure`) и тем самым разрешал им лежать рядом с рабочими
    # файлами вечно; 25.10.2026 они сняты по §8.23, а объявление состояния
    # осталось: копии настроек корпусов пишет панель при каждом сохранении.
    $declaredRules = @(
        @{ Dir = 'config'; Pattern = '\\.yaml\\.bak\\.\\d{8}-\\d{6}-[a-z]+$';
           Reason = 'копии настроек корпусов: их пишет панель, это состояние, а не исходник продукта' }
    )
"""

OLD_ROOTS = "    $roots = @('src', 'tools', 'tests', 'scripts', 'docs/skills', 'harness/skills')"
NEW_ROOTS = ("    # Корни расширены 25.10.2026 (ПРОМТ-И13): копии лежали в `config`, `catalog`,\n"
             "    # `admin`, `docs` и в корне дерева, то есть рядом с рабочими файлами и вне\n"
             "    # осмотра. `docs` и `harness` взяты целиком: копия рядом с документом — тот же\n"
             "    # дефект, что копия рядом с кодом.\n"
             "    $roots = @('src', 'tools', 'tests', 'scripts', 'docs', 'harness', 'config', 'catalog', 'admin')")

OLD_LOOP = """        $examined++
        foreach ($file in (Get-ChildItem -LiteralPath $dir -Recurse -File -Force -ErrorAction SilentlyContinue)) {
            if ($file.FullName -match $script:CodeExclusionPattern) { continue }
            if (-not ($file.Name -match '\\.(bak|orig|old|save|before|after)(\\.|$)' -or $file.Name -match '\\.bak-')) { continue }
            $examined++
            $relative = Get-RelativePath $file.FullName
            if ($baseline -contains $relative) { continue }
            $problems.Add("новая копия исходника рядом с рабочим файлом: $relative")
        }
"""

NEW_LOOP = """        $examined++
        foreach ($file in (Get-ChildItem -LiteralPath $dir -Recurse -File -Force -ErrorAction SilentlyContinue)) {
            if ($file.FullName -match $script:CodeExclusionPattern) { continue }
            if (-not ($file.Name -match '\\.(bak|orig|old|save|before|after)(\\.|$)' -or $file.Name -match '\\.bak-')) { continue }
            $found.Add([pscustomobject]@{
                Relative = (Get-RelativePath $file.FullName)
                Name = $file.Name
            })
        }
    }

    # Файлы корня дерева: `AGENTS.md.bak-*` и подобные копии жили именно здесь и
    # в обход не попадали ни одним корнем.
    $examined++
    foreach ($file in (Get-ChildItem -LiteralPath $script:ProjectRoot -File -Force -ErrorAction SilentlyContinue)) {
        if (-not ($file.Name -match '\\.(bak|orig|old|save|before|after)(\\.|$)' -or $file.Name -match '\\.bak-')) { continue }
        $found.Add([pscustomobject]@{ Relative = $file.Name; Name = $file.Name })
    }

    # Норма, объявленная с причиной, не прячет копию исходника: она узкая по
    # двум признакам и проверяется с двух сторон.
    $declaredHits = 0
    foreach ($rule in $declaredRules) {
        $examined++
        $covered = @($found | Where-Object { $_.Relative -like "$($rule.Dir)/*" -and $_.Name -match $rule.Pattern })
        if ($covered.Count -eq 0) {
            $problems.Add("объявление копий состояния в «$($rule.Dir)» устарело: ни одного файла оно не накрывает")
        }
        $outside = @($found | Where-Object { $_.Relative -notlike "$($rule.Dir)/*" -and $_.Name -match $rule.Pattern })
        if ($outside.Count -gt 0) {
            $problems.Add("образец объявления «$($rule.Dir)» накрывает копии вне своего каталога: $(($outside | ForEach-Object { $_.Relative }) -join ', ') — так можно спрятать копию исходника")
        }
        $declaredHits += $covered.Count
    }

    foreach ($file in $found) {
        $examined++
        $rule = $declaredRules | Where-Object { $file.Relative -like "$($_.Dir)/*" -and $file.Name -match $_.Pattern } | Select-Object -First 1
        if ($rule) { continue }
        $problems.Add("новая копия рядом с рабочим файлом: $($file.Relative)")
    }
    Write-Host "    копий найдено: $($found.Count), из них объявлено состоянием: $declaredHits"
"""


def main() -> int:
    text = CHECKER.read_text(encoding="utf-8")
    for old, new in ((OLD_BASELINE, NEW_BASELINE), (OLD_ROOTS, NEW_ROOTS),
                     (OLD_LOOP + "    }\n", NEW_LOOP)):
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old.strip().splitlines()[0][:70]}")
            return 1
        text = text.replace(old, new)

    # коллекция находок создаётся рядом с прочими переменными функции
    old_head = ("function Test-SourceMaterialHygiene {")
    idx = text.find(old_head)
    if idx < 0:
        print("ОТКАЗ: функция не найдена")
        return 1
    marker = "    $problems = [System.Collections.Generic.List[string]]::new()\n    $examined = 0\n"
    loop_start = text.find(marker, idx)
    if loop_start < 0:
        print("ОТКАЗ: шапка функции не совпала")
        return 1
    text = (text[:loop_start] + marker + "    $found = [System.Collections.Generic.List[object]]::new()\n"
            + text[loop_start + len(marker):])
    CHECKER.write_bytes(text.encode("utf-8"))
    print("  Test-SourceMaterialHygiene: корни расширены, baseline заменён объявленной нормой")
    return 0


if __name__ == "__main__":
    sys.exit(main())
